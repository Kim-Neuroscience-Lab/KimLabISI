import pco

cam = pco.Camera()
cfg = cam.configuration

print("Current PCO configuration:")
for k, v in sorted(cfg.items()):
    print(f"  {k}: {v}")

cam.close()
