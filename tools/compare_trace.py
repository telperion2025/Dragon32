import re
import subprocess
import sys

N = 500

xroar = subprocess.run(
    ["/opt/homebrew/bin/xroar", "-machine", "dragon32", "-extbas", "/Users/andrewchristison/Dragon32/roms/d32.rom",
     "-timeout", "1", "-trace"],
    capture_output=True, text=True, timeout=10
)
xroar_pcs = []
for line in xroar.stdout.splitlines():
    m = re.match(r"([0-9a-f]{4})\|", line)
    if m:
        # Skip the initial reset-vector fetch ($fffe) to align with our trace.
        if not xroar_pcs and m.group(1) == "fffe":
            continue
        xroar_pcs.append(m.group(1))
        if len(xroar_pcs) >= N:
            break

our = subprocess.run(
    [sys.executable, "-m", "dragon32.trace", str(N)],
    capture_output=True, text=True, timeout=30,
    cwd="/Users/andrewchristison/Dragon32",
    env={"PYTHONPATH": "/Users/andrewchristison/Dragon32"},
)
our_pcs = []
for line in our.stdout.splitlines():
    m = re.match(r"([0-9a-f]{4})\|", line)
    if m:
        our_pcs.append(m.group(1))
        if len(our_pcs) >= N:
            break

print("XRoar PCs:", xroar_pcs[:N])
print("Ours   PCs:", our_pcs[:N])

mismatch = None
for i, (a, b) in enumerate(zip(xroar_pcs, our_pcs)):
    if a != b:
        mismatch = i
        break

if mismatch is None:
    print(f"First {min(len(xroar_pcs), len(our_pcs))} PCs match.")
else:
    print(f"First mismatch at index {mismatch}: xroar={xroar_pcs[mismatch]} ours={our_pcs[mismatch]}")