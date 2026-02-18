# Samsung PyTorch Extension Library (SPEL)

## Description

SPEL is a framework for integrating new devices easily, without needing extensive knowledge of PyTorch internals and out-of-tree integration. Initial code based on Pytorch's Openreg extension, an example implementation of an out-of-tree backend. Initial commit taken from the v2.10.0 tag which is the latest as of 2/12/2026: https://github.com/pytorch/pytorch/tree/v2.10.0/test/cpp_extensions/open_registration_extension/torch_openreg

### Supported OS List

- Ubuntu 24.04

## Build

Clone this repo and install the dependencies using the dependency install script. Then use the build script to generate a release wheel or install directly to the system in editable mode.

```bash
sudo ./scripts/dependencies/install.sh

./scripts/build.sh -h

# Release wheel
./scripts/build.sh -r

# Or install directly to the venv set up by install.sh and run UTs
./scripts/build.sh -t
```
### Install
To install the generated wheel or to try the SPEL backend manually, activate the venv first then install the wheel or make changes.
```bash
source /usr/local/svk/spel/venv/bin/activate
# If release was generated
pip install dist/*.whl
```
