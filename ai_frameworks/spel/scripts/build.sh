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
BUILD_RELEASE=false
RUN_TESTS=false
# MAKE_INSTALL=false

help()
{
    # Exit with 0 by default - otherwise used passed value
    local EXIT_CODE="${1-0}"

    # Display Help
    echo "Build script for $SVK_PROJECT_NAME"
    echo
    echo "Syntax: build.sh [-r|t|p|h]"
    echo "options:"
    echo "-r | --release"
    echo "  Release build. Generates RPMs on Rockylinux or Debian Packages on Ubuntu."
    echo "  If selected, all other build options are ignored."
    echo "-t | --run-tests"
    echo "  Execute unit tests for $SVK_PROJECT_NAME and generate code coverage reports."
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

build_feature() {
    # Optionally execute tests
    if $RUN_TESTS; then
        # Using setup.py to stop pip from putting stub.o into /tmp
        CMAKE_OPTIONS="${CMAKE_OPTIONS[0]}" python setup.py build_ext --inplace
        execute_tests
    else
        CMAKE_OPTIONS="${CMAKE_OPTIONS[0]}" python -m pip install -v --no-build-isolation -e .
        echo "Skipping test execution"
    fi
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
    
    # Generate coverage reports and display results with summary to terminal
    echo "Generating coverage reports"
    # Generate C++ coverage reports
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
        "$BUILD_DIR"
    
    # Create merged coverage report
    python "$PROJECT_ROOT/scripts/merge_cov.py"
}

build_deb() {
    # Debian Package vars
    # local DEBIAN_DIR="$BUILD_DIR/debian"

    # Only build Debian Package on supported OS
    if [[ "$ID" == "ubuntu" ]]; then
        python -m build --wheel --no-isolation
    else
        echo "Skipping $SVK_PROJECT_NAME Debian package build for OS: $ID"
    fi
}

parse_options "$@"
get_os_version
get_git_version
activate_venv

if $BUILD_RELEASE; then
    # Build release packages
    build_deb
else
    build_feature
fi
