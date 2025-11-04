"""
PCO Camera Configuration Test
Tests exposure time, delay time, and trigger configuration to diagnose 1 FPS issue.
"""
import pco
import time

def test_pco_configuration():
    print("=" * 60)
    print("PCO Camera Configuration Test")
    print("=" * 60)

    cam = pco.Camera()

    # Test 1: Initial configuration
    print("\n[TEST 1] Initial configuration:")
    cfg = cam.configuration
    print(f"  Exposure time: {cfg.get('exposure time')}")
    print(f"  Delay time: {cfg.get('delay time')}")
    print(f"  Trigger: {cfg.get('trigger')}")
    print(f"  Pixel rate: {cfg.get('pixel rate')}")

    # Test 2: Set configuration in milliseconds
    print("\n[TEST 2] Setting config with milliseconds...")
    print("  Setting: exposure=1.0ms, delay=32.0ms")
    try:
        cam.configuration = {
            'trigger': 'auto sequence',
            'exposure time': 1.0,
            'delay time': 32.0,
        }
        time.sleep(0.5)

        cfg = cam.configuration
        print(f"  Result: exposure={cfg.get('exposure time')}, delay={cfg.get('delay time')}")

        if abs(cfg.get('exposure time') - 1.0) > 0.01:
            print("  WARNING: Milliseconds didn't work!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # Test 3: Set configuration in seconds
    print("\n[TEST 3] Setting config with seconds...")
    print("  Setting: exposure=0.001s (1ms), delay=0.032s (32ms)")
    try:
        cam.configuration = {
            'trigger': 'auto sequence',
            'exposure time': 0.001,
            'delay time': 0.032,
        }
        time.sleep(0.5)

        cfg = cam.configuration
        print(f"  Result: exposure={cfg.get('exposure time')}, delay={cfg.get('delay time')}")

        if abs(cfg.get('exposure time') - 0.001) > 0.00001:
            print("  WARNING: Seconds didn't work!")
    except Exception as e:
        print(f"  ERROR: {e}")

    # Test 4: Check if record() resets configuration
    print("\n[TEST 4] Testing if record() resets configuration...")
    cfg_before = cam.configuration.copy()
    print(f"  Before record(): exposure={cfg_before.get('exposure time')}")

    cam.record(number_of_images=100, mode='ring buffer')
    time.sleep(1.0)

    cfg_after = cam.configuration
    print(f"  After record(): exposure={cfg_after.get('exposure time')}")

    if abs(cfg_before.get('exposure time') - cfg_after.get('exposure time')) > 0.00001:
        print("  WARNING: record() changed the configuration!")
    else:
        print("  OK: record() preserved configuration")

    # Test 5: Try setting config AFTER record()
    print("\n[TEST 5] Setting config AFTER record()...")
    print("  Setting: exposure=0.001s (1ms), delay=0.032s (32ms)")
    try:
        cam.configuration = {
            'trigger': 'auto sequence',
            'exposure time': 0.001,
            'delay time': 0.032,
        }
        time.sleep(0.5)

        cfg = cam.configuration
        print(f"  Result: exposure={cfg.get('exposure time')}, delay={cfg.get('delay time')}")
        print(f"  Frame time = exposure + delay = {cfg.get('exposure time') + cfg.get('delay time')} seconds")
        print(f"  Expected FPS = {1.0 / (cfg.get('exposure time') + cfg.get('delay time')):.2f}")
    except Exception as e:
        print(f"  ERROR: {e}")

    # Test 6: Capture actual frame timestamps
    print("\n[TEST 6] Measuring actual frame rate...")
    timestamps = []
    for i in range(10):
        image, metadata = cam.image()
        timestamps.append(time.time())
        if i > 0:
            fps = 1.0 / (timestamps[-1] - timestamps[-2])
            print(f"  Frame {i}: {fps:.2f} FPS")

    cam.stop()
    cam.close()

    print("\n" + "=" * 60)
    print("Test Complete")
    print("=" * 60)

if __name__ == '__main__':
    test_pco_configuration()
