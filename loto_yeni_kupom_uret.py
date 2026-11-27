import pathlib, subprocess, sys
root = pathlib.Path(__file__).resolve().parent
motor = root / "mandel_quantum_motor.py"
result = subprocess.run([sys.executable, str(motor)], cwd=root)
sys.exit(result.returncode)
