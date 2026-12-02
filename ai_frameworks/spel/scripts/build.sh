#!/usr/bin/env bash
set -eu

# The name of this project
SVK_PROJECT_NAME='SPEL'

# Path variables
SCRIPT_DIR=$(cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd)
PROJECT_ROOT=$(realpath "$SCRIPT_DIR/..")
BUILD_DIR="$PROJECT_ROOT/build"
REPORTS_DIR="$BUILD_DIR/reports"
TESTS_DIR="$PROJECT_ROOT/tests"
VENV_DIR=/usr/local/svk/spel/venv

# Default build options
CMAKE_OPTIONS=()
NDC_BACKEND_TYPE=sim
BUILD_RELEASE=false
RUN_TESTS=false
RUN_DEMO=false
DEMO_BACKEND=""
# MAKE_INSTALL=false

help()
{
    # Exit with 0 by default - otherwise used passed value
    local EXIT_CODE="${1-0}"

    # Display Help
    echo "Build script for $SVK_PROJECT_NAME"
    echo
    echo "Syntax: build.sh [-r|t|d|w|h]"
    echo "options:"
    echo "-r | --release"
    echo "  Release build. Generates RPMs on Rockylinux or Debian Packages on Ubuntu."
    echo "  If selected, all other build options are ignored."
    echo "-t | --run-tests"
    echo "  Execute unit tests (Python and C++) for $SVK_PROJECT_NAME and generate code coverage reports."
    echo "-d | --demo [BACKEND]"
    echo "  Run the Qwen3-0.6B demo script on the spel device."
    echo "  Optionally specify a SPEL backend name (e.g. openreg). Omit to use the default spel device."
    echo "-w | --hw"
    echo "  Build with ndc_hw backend instead of ndc_sim (default)."
    echo "-h | --help"
    echo "  Print this help."
    exit "$EXIT_CODE"
}

parse_options()
{
    while [[ $# -gt 0 ]];
    do
    case $1 in
        -r|--release)
        BUILD_RELEASE=true
        shift
        ;;
        -t|--run-tests)
        RUN_TESTS=true
        CMAKE_OPTIONS+=("-DWITH_COVERAGE=ON")
        WITH_COVERAGE=ON
        shift
        ;;
        -d|--demo)
        RUN_DEMO=true
        shift
        # Optional backend name (next arg, if not a flag)
        if [[ $# -gt 0 && "$1" != -* ]]; then
            DEMO_BACKEND="$1"
            shift
        fi
        ;;
        -w|--hw)
        NDC_BACKEND_TYPE=hw
        shift
        ;;
        -h|--help)
        help
        ;;
        *)
        echo "Invalid option provided. See usage details below:"
        help 1
        ;;
    esac
    done
}

activate_venv() {
    if [[ ! -d $VENV_DIR ]]; then
        echo "Python virtual environment does not exist!"
        echo "Execute dependency install script and try again: ./scripts/dependencies/install.sh"
        exit 1
    else
        # shellcheck disable=SC1091
        source "$VENV_DIR/bin/activate"
        echo "none"
    fi
}

get_os_version() {
    # Determine OS ID from /etc/os-release
    if [[ -e /etc/os-release ]]; then
        # shellcheck disable=SC1091
        source "/etc/os-release"
    else
        echo "ERROR: Unknown build OS"
        exit 1
    fi
    echo "Build OS is: $ID ${VERSION_ID%%.*}"
}

get_git_version() {
    # Get Git version from tag without the preceeding 'v'
    echo "Determining version from git tag"
    GIT_VERSION=$("$SCRIPT_DIR"/get_version.sh --no-v)

    echo "Building $SVK_PROJECT_NAME version: $GIT_VERSION"
}

run_demo() {
    DEMO_DIR="$PROJECT_ROOT/demo_scripts"
    DEMO_SCRIPT="$DEMO_DIR/run_qwen3.py"
    MODEL_DIR="$DEMO_DIR/qwen3-0.6B"

    if [[ ! -d "$MODEL_DIR" ]]; then
        echo "Model weights not found at $MODEL_DIR. Downloading from Hugging Face..."
        (cd "$DEMO_DIR" && hf download Qwen/Qwen3-0.6B --local-dir ./qwen3-0.6B)
    fi

    DEMO_ARGS=(--device spel --check)
    if [[ -n "$DEMO_BACKEND" ]]; then
        DEMO_ARGS+=(--backend "$DEMO_BACKEND")
    fi
    echo "Running Qwen3 demo on spel device${DEMO_BACKEND:+ (backend: $DEMO_BACKEND)}..."
    python "$DEMO_SCRIPT" "${DEMO_ARGS[@]}"
}

build_feature() {
    # Optionally execute tests
    # Convert CMAKE_OPTIONS array to space-separated string for environment variable
    CMAKE_OPTIONS_STR="${CMAKE_OPTIONS[*]:-}"
    # Export CMAKE_ARGS as a space-separated string that setup.py will parse
    export CMAKE_ARGS="$CMAKE_OPTIONS_STR"
    python -m pip install -v --no-build-isolation -e .
    if $RUN_TESTS; then
        execute_tests
    else
        echo "Skipping test execution"
    fi
    if $RUN_DEMO; then
        run_demo
    fi
}

execute_cpp_tests() {
    # Configure, build, and run C++ tests
    echo "Configuring C++ tests..."
    CPP_BUILD_DIR="$PROJECT_ROOT/build_tests"
    LIB_DIR="$PROJECT_ROOT/torch_spel/lib"

    # Check that pip install has been run
    if [ ! -f "${LIB_DIR}/libtorch_spel.so" ]; then
        echo "Error: ${LIB_DIR}/libtorch_spel.so not found."
        echo "Build with 'pip install --no-build-isolation -e .' first."
        exit 1
    fi

    # Resolve PyTorch path (filter out SPEL initialization messages)
    PYTORCH_INSTALL_DIR=$(python -c "import torch; import os; print(os.path.dirname(torch.__file__))" 2>&1 | grep -E '^/')

    # Configure CMake - pass WITH_COVERAGE if enabled
    cmake -S "$PROJECT_ROOT/tests/cpp" -B "$CPP_BUILD_DIR" \
        -DPYTORCH_INSTALL_DIR="${PYTORCH_INSTALL_DIR}" \
        -DTORCH_SPEL_LIB_DIR="${LIB_DIR}" \
        -DTORCH_SPEL_ROOT="${PROJECT_ROOT}" \
        -DCMAKE_MODULE_PATH="${PROJECT_ROOT}/cmake" \
        -DWITH_COVERAGE="${WITH_COVERAGE:-OFF}"

    # Build C++ tests
    echo "Building C++ tests..."
    cmake --build "$CPP_BUILD_DIR" --target torch_spel_tests torch_spel_allocator_tests -- -j"$(nproc)"

    # Run C++ tests
    echo "Running C++ unit tests..."
    export LD_LIBRARY_PATH="${LIB_DIR}:${PYTORCH_INSTALL_DIR}/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    pushd "$CPP_BUILD_DIR"
        ctest --output-on-failure

    # Return to project root
    popd
}

execute_tests() {
    # Execute unit tests
    echo "Running unit tests..."
    mkdir --verbose --parent "$REPORTS_DIR"
    # test execution goes below
    # Generates coverage for python
    python -m pytest \
        --cov="$PROJECT_ROOT" \
        --cov-report=term-missing \
        --cov-report=xml:"$REPORTS_DIR/python_coverage.xml" \
        --junit-xml="$REPORTS_DIR/gitlab_junit.xml" \
        "$TESTS_DIR"

    # Run C++ tests
    echo "Running C++ tests..."
    execute_cpp_tests

    # Generate coverage reports and display results with summary to terminal
    echo "Generating coverage reports"
    # Generate C++ coverage reports
    # Exclude the backends dir from coverage since it's for testing
    # Include build_tests/ for allocator test coverage data
    gcovr \
        --decisions \
        --exclude-throw-branches \
        --exclude-unreachable-branches \
        --xml "$REPORTS_DIR/cpp_gitlab_coverage.xml" \
        --sonarqube "$REPORTS_DIR/cpp_sonar_coverage.xml" \
        --txt-metric line --txt \
        --print-summary \
        --root "$PROJECT_ROOT" \
        --exclude "$PROJECT_ROOT/build" \
        --exclude "$PROJECT_ROOT/build_tests" \
        --exclude "$PROJECT_ROOT/tests/cpp" \
        "$BUILD_DIR" \
        "$CPP_BUILD_DIR"

    # Create merged coverage report
    python "$PROJECT_ROOT/scripts/merge_cov.py"
}

build_deb() {
    # Debian Package vars
    # local DEBIAN_DIR="$BUILD_DIR/debian"

    # Only build Debian Package on supported OS
    if [[ "$ID" == "ubuntu" ]]; then
        CMAKE_OPTIONS_STR="${CMAKE_OPTIONS[*]:-}"
        export CMAKE_ARGS="$CMAKE_OPTIONS_STR"
        python -m build --wheel --no-isolation
    else
        echo "Skipping $SVK_PROJECT_NAME Debian package build for OS: $ID"
    fi
}

parse_options "$@"
# Add the backend type after parsing so -w doesn't drop other options (e.g. -t)
CMAKE_OPTIONS+=("-DNDC_BACKEND_TYPE=$NDC_BACKEND_TYPE")
get_os_version
get_git_version
activate_venv

if $BUILD_RELEASE; then
    # Build release packages
    build_deb
else
    build_feature
fi
