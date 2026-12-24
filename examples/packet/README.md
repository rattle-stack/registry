# Decode the same three bytes two ways

Imagine a packet starts with the three bytes `00 01 02`, most significant first. Its length is 258. The [sample packet reader](https://github.com/rattle-stack/tools/tree/rattle-init-v0.3.0/init/examples/sample_data) reads the full 24-bit field. The [Core byte library](https://github.com/rattle-stack/core/tree/v0.3.0/bytes) reads just the first two, and the caller multiplies that prefix by 256 and adds the last byte.

The [caller](src/lib.rt) requires both answers to agree for **every** possible combination of three bytes. The [negative control](wrong/src/lib.rt) reverses the first two arguments. It still returns a number that fits, but for the example above its result is 65,538. A range check alone would miss that error.

## Run the check

Use a trusted checkout on x86-64 Linux with AVX2, a [working Rattle toolchain](https://github.com/rattle-stack/core#build-and-check) and Python 3.11+. From the registry root, create a fresh local copy of the reviewed metadata and run the check.

```sh
python3 -B scripts/build.py --output public
bash examples/packet/check.sh
```

The script resolves both packages from the public registry, compares the recorded module and source metadata hashes with this checkout, repeats the build with a frozen lock, and checks for the specific failed agreement condition. Use the same revision as the deployed registry when testing. An unrelated compiler failure cannot pass the control.
