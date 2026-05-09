
import math
import time
import keyboard
from coppeliasim_zmqremoteapi_client import RemoteAPIClient

# =========================================================
# KONFIGURASI ROOT OBJECT
# =========================================================
NAO_CANDIDATES = ['/NAO', '/NAO#0', '/NAO1']

# =========================================================
# KONFIGURASI GERAK ROOT
# =========================================================
MAX_LINEAR_SPEED = 0.12   # meter/detik
MAX_TURN_SPEED = 1.00     # rad/detik

LINEAR_ACCEL = 0.25       # m/s^2
TURN_ACCEL = 2.50         # rad/s^2

SLEEP_TIME = 0.01

# =========================================================
# KONFIGURASI GAIT / ANIMASI
# =========================================================
STEP_FREQ = 1.5            # Hz
HIP_PITCH_AMP = 0.22       # rad
KNEE_PITCH_AMP = 0.35      # rad
ANKLE_PITCH_AMP = 0.14     # rad
HIP_ROLL_AMP = 0.05        # rad
SHOULDER_SWING_AMP = 0.28  # rad

# =========================================================
# KONFIGURASI TANGAN MANUAL
# =========================================================
ARM_SPEED = 1.8  # rad/s, kecepatan transisi pose tangan

# Pose tangan default / turun
ARM_DOWN = {
    'LShoulderPitch': 1.40,
    'RShoulderPitch': 1.40,
    'LShoulderRoll': 0.15,
    'RShoulderRoll': -0.15,
}

# Pose tangan terangkat ke depan
ARM_UP = {
    'LShoulderPitch': 0.30,
    'RShoulderPitch': 0.30,
    'LShoulderRoll': 0.15,
    'RShoulderRoll': -0.15,
}

# Pose berdiri dasar
STAND_POSE = {
    'LHipPitch': -0.10,
    'RHipPitch': -0.10,
    'LKneePitch': 0.20,
    'RKneePitch': 0.20,
    'LAnklePitch': -0.10,
    'RAnklePitch': -0.10,
    'LHipRoll': 0.00,
    'RHipRoll': 0.00,

    'LShoulderPitch': ARM_DOWN['LShoulderPitch'],
    'RShoulderPitch': ARM_DOWN['RShoulderPitch'],
    'LShoulderRoll': ARM_DOWN['LShoulderRoll'],
    'RShoulderRoll': ARM_DOWN['RShoulderRoll'],
}

# Joint yang akan dipakai
JOINTS_USED = [
    'LHipPitch', 'RHipPitch',
    'LKneePitch', 'RKneePitch',
    'LAnklePitch', 'RAnklePitch',
    'LHipRoll', 'RHipRoll',
    'LShoulderPitch', 'RShoulderPitch',
    'LShoulderRoll', 'RShoulderRoll'
]


def get_first_existing_object(sim, candidates):
    last_error = None
    for path in candidates:
        try:
            handle = sim.getObject(path)
            print(f'[INFO] Object ditemukan: {path}')
            return handle, path
        except Exception as e:
            last_error = e
    raise RuntimeError(
        f'Object tidak ditemukan.\n'
        f'Kandidat yang dicoba: {candidates}\n'
        f'Error terakhir: {last_error}'
    )


def move_towards(current, target, max_delta):
    if current < target:
        return min(current + max_delta, target)
    elif current > target:
        return max(current - max_delta, target)
    return current


def clamp(value, low, high):
    return max(low, min(high, value))


def main():
    # =====================================================
    # KONEKSI KE COPPELIASIM
    # =====================================================
    client = RemoteAPIClient()
    sim = client.require('sim')

    # Ambil handle root object NAO
    nao, nao_path = get_first_existing_object(sim, NAO_CANDIDATES)

    # Ambil handle joint
    joints = {}
    for joint_name in JOINTS_USED:
        candidates = []
        for root in NAO_CANDIDATES:
            candidates.append(f'{root}/{joint_name}')
            candidates.append(f'{root}/{joint_name}Joint')
        candidates += [f'/{joint_name}', f'/{joint_name}Joint']

        handle, found_path = get_first_existing_object(sim, candidates)
        joints[joint_name] = handle
        print(f'[INFO] Joint {joint_name} -> {found_path}')

    # =====================================================
    # MODE SIMULASI SINKRON
    # =====================================================
    sim.setStepping(True)
    sim.startSimulation()

    print('=================================================')
    print(' NAO MANUAL CONTROL + WALK ANIMATION + ARM POSE ')
    print('=================================================')
    print(f'Root object : {nao_path}')
    print('W = maju')
    print('S = mundur')
    print('A = putar kiri')
    print('D = putar kanan')
    print('-----------------------------------------------')
    print('U = angkat 2 tangan')
    print('J = turunkan 2 tangan')
    print('I = angkat tangan kiri')
    print('K = turunkan tangan kiri')
    print('O = angkat tangan kanan')
    print('L = turunkan tangan kanan')
    print('P = kembali ke ayunan tangan otomatis')
    print('ESC = keluar')
    print('-----------------------------------------------')

    # State kontrol root
    v_current = 0.0
    w_current = 0.0

    # State gait
    gait_phase = 0.0

    # =====================================================
    # STATE TANGAN MANUAL
    # =====================================================
    arm_auto_swing = True
    left_arm_up = False
    right_arm_up = False

    # Current arm pose (untuk smoothing)
    arm_current = {
        'LShoulderPitch': ARM_DOWN['LShoulderPitch'],
        'RShoulderPitch': ARM_DOWN['RShoulderPitch'],
        'LShoulderRoll': ARM_DOWN['LShoulderRoll'],
        'RShoulderRoll': ARM_DOWN['RShoulderRoll'],
    }

    last_time = time.time()

    try:
        while True:
            now = time.time()
            dt = min(now - last_time, 0.03)
            last_time = now

            if keyboard.is_pressed('esc'):
                break

            # =================================================
            # TARGET KECEPATAN DARI KEYBOARD
            # =================================================
            v_target = 0.0
            w_target = 0.0

            if keyboard.is_pressed('w'):
                v_target += MAX_LINEAR_SPEED
            if keyboard.is_pressed('s'):
                v_target -= MAX_LINEAR_SPEED
            if keyboard.is_pressed('a'):
                w_target += MAX_TURN_SPEED
            if keyboard.is_pressed('d'):
                w_target -= MAX_TURN_SPEED

            # =================================================
            # KONTROL MANUAL POSE TANGAN
            # =================================================
            if keyboard.is_pressed('u'):
                arm_auto_swing = False
                left_arm_up = True
                right_arm_up = True

            if keyboard.is_pressed('j'):
                arm_auto_swing = False
                left_arm_up = False
                right_arm_up = False

            if keyboard.is_pressed('i'):
                arm_auto_swing = False
                left_arm_up = True

            if keyboard.is_pressed('k'):
                arm_auto_swing = False
                left_arm_up = False

            if keyboard.is_pressed('o'):
                arm_auto_swing = False
                right_arm_up = True

            if keyboard.is_pressed('l'):
                arm_auto_swing = False
                right_arm_up = False

            # Balik ke mode ayun otomatis saat jalan
            if keyboard.is_pressed('p'):
                arm_auto_swing = True

            # Haluskan perubahan kecepatan
            v_current = move_towards(v_current, v_target, LINEAR_ACCEL * dt)
            w_current = move_towards(w_current, w_target, TURN_ACCEL * dt)

            # =================================================
            # GERAK ROOT NAO
            # =================================================
            pos = sim.getObjectPosition(nao, -1)
            ori = sim.getObjectOrientation(nao, -1)
            yaw = ori[2]

            yaw += w_current * dt
            dx = v_current * math.cos(yaw) * dt
            dy = v_current * math.sin(yaw) * dt

            sim.setObjectOrientation(nao, -1, [ori[0], ori[1], yaw])
            sim.setObjectPosition(nao, -1, [pos[0] + dx, pos[1] + dy, pos[2]])

            # =================================================
            # ANIMASI KAKI DAN TANGAN
            # =================================================
            targets = dict(STAND_POSE)

            moving = abs(v_current) > 0.01 or abs(w_current) > 0.03

            if moving:
                gait_phase += 2.0 * math.pi * STEP_FREQ * dt

                # Skala animasi berdasarkan besar gerak
                speed_scale = clamp(
                    abs(v_current) / MAX_LINEAR_SPEED +
                    0.4 * abs(w_current) / MAX_TURN_SPEED,
                    0.20, 1.00
                )

                # Fase kaki kiri dan kanan beda 180 derajat
                phL = gait_phase
                phR = gait_phase + math.pi

                # Pitch kaki
                targets['LHipPitch'] = -0.10 + HIP_PITCH_AMP * speed_scale * math.sin(phL)
                targets['RHipPitch'] = -0.10 + HIP_PITCH_AMP * speed_scale * math.sin(phR)

                # Lutut lebih menekuk saat fase ayun
                targets['LKneePitch'] = 0.20 + KNEE_PITCH_AMP * speed_scale * max(0.0, math.sin(phL))
                targets['RKneePitch'] = 0.20 + KNEE_PITCH_AMP * speed_scale * max(0.0, math.sin(phR))

                # Pergelangan kaki mengikuti langkah
                targets['LAnklePitch'] = -0.10 - ANKLE_PITCH_AMP * speed_scale * math.sin(phL)
                targets['RAnklePitch'] = -0.10 - ANKLE_PITCH_AMP * speed_scale * math.sin(phR)

                # Sedikit shifting ke kiri-kanan
                roll = HIP_ROLL_AMP * speed_scale * math.sin(gait_phase + math.pi / 2.0)
                targets['LHipRoll'] = roll
                targets['RHipRoll'] = -roll

                # Ayunan tangan otomatis hanya aktif jika arm_auto_swing = True
                if arm_auto_swing:
                    targets['LShoulderPitch'] = ARM_DOWN['LShoulderPitch'] + SHOULDER_SWING_AMP * speed_scale * math.sin(phR)
                    targets['RShoulderPitch'] = ARM_DOWN['RShoulderPitch'] + SHOULDER_SWING_AMP * speed_scale * math.sin(phL)
                    targets['LShoulderRoll'] = ARM_DOWN['LShoulderRoll']
                    targets['RShoulderRoll'] = ARM_DOWN['RShoulderRoll']

            # =================================================
            # OVERRIDE POSE TANGAN MANUAL
            # =================================================
            if not arm_auto_swing:
                left_target_pitch = ARM_UP['LShoulderPitch'] if left_arm_up else ARM_DOWN['LShoulderPitch']
                right_target_pitch = ARM_UP['RShoulderPitch'] if right_arm_up else ARM_DOWN['RShoulderPitch']

                left_target_roll = ARM_UP['LShoulderRoll'] if left_arm_up else ARM_DOWN['LShoulderRoll']
                right_target_roll = ARM_UP['RShoulderRoll'] if right_arm_up else ARM_DOWN['RShoulderRoll']

                arm_current['LShoulderPitch'] = move_towards(
                    arm_current['LShoulderPitch'], left_target_pitch, ARM_SPEED * dt
                )
                arm_current['RShoulderPitch'] = move_towards(
                    arm_current['RShoulderPitch'], right_target_pitch, ARM_SPEED * dt
                )
                arm_current['LShoulderRoll'] = move_towards(
                    arm_current['LShoulderRoll'], left_target_roll, ARM_SPEED * dt
                )
                arm_current['RShoulderRoll'] = move_towards(
                    arm_current['RShoulderRoll'], right_target_roll, ARM_SPEED * dt
                )

                targets['LShoulderPitch'] = arm_current['LShoulderPitch']
                targets['RShoulderPitch'] = arm_current['RShoulderPitch']
                targets['LShoulderRoll'] = arm_current['LShoulderRoll']
                targets['RShoulderRoll'] = arm_current['RShoulderRoll']

            else:
                # Kalau balik ke auto swing, arm_current ikut disamakan agar transisinya halus
                arm_current['LShoulderPitch'] = targets['LShoulderPitch']
                arm_current['RShoulderPitch'] = targets['RShoulderPitch']
                arm_current['LShoulderRoll'] = targets['LShoulderRoll']
                arm_current['RShoulderRoll'] = targets['RShoulderRoll']

            # Kirim target joint
            for joint_name, handle in joints.items():
                sim.setJointTargetPosition(handle, targets[joint_name])

            sim.step()
            time.sleep(SLEEP_TIME)

    finally:
        # Kembalikan ke pose berdiri
        for joint_name, handle in joints.items():
            sim.setJointTargetPosition(handle, STAND_POSE[joint_name])

        for _ in range(10):
            sim.step()

        sim.stopSimulation()
        print('[INFO] Simulasi dihentikan.')


if __name__ == '__main__':
    main()
