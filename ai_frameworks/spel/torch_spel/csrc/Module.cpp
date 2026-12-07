#include <ATen/Context.h>

#include <torch/csrc/Exceptions.h>
#include <torch/csrc/utils.h>
#include <torch/csrc/utils/device_lazy_init.h>
#include <torch/csrc/utils/object_ptr.h>
#include <torch/csrc/utils/python_numbers.h>

#include <runtime/SpelFunctions.h>

#include <SpelBackendInit.h>
#include <SpelRegistry.h>

static PyObject* _initExtension(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS

  torch::utils::register_fork_handler_for_device_init(at::kPrivateUse1);
  at::globalContext().lazyInitDevice(c10::DeviceType::PrivateUse1);

  Py_RETURN_NONE;
  END_HANDLE_TH_ERRORS
}

static PyObject* _isInBadFork(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  return PyBool_FromLong(torch::utils::is_device_in_bad_fork(at::kPrivateUse1));
  END_HANDLE_TH_ERRORS
}

// LITERALINCLUDE START: SPEL GET DEFAULT GENERATOR
static PyObject* _getDefaultGenerator(PyObject* self, PyObject* arg) {
  HANDLE_TH_ERRORS
  TORCH_CHECK(
      THPUtils_checkLong(arg),
      "_get_default_generator expects an int, but got ",
      THPUtils_typename(arg));
  auto idx = static_cast<int>(THPUtils_unpackLong(arg));

  torch::utils::register_fork_handler_for_device_init(at::kPrivateUse1);
  return THPGenerator_initDefaultGenerator(at::globalContext().defaultGenerator(
      c10::Device(c10::DeviceType::PrivateUse1, idx)));

  END_HANDLE_TH_ERRORS
}
// LITERALINCLUDE END: SPEL GET DEFAULT GENERATOR

// LITERALINCLUDE START: MODULE SET DEVICE HELPER

PyObject* _setDevice(PyObject* self, PyObject* arg) {
  HANDLE_TH_ERRORS
  TORCH_CHECK(THPUtils_checkLong(arg), "invalid argument to setDevice");
  auto device = THPUtils_unpackDeviceIndex(arg);
  torch::utils::device_lazy_init(at::kPrivateUse1);
  c10::spel::set_device(device);

  Py_RETURN_NONE;
  END_HANDLE_TH_ERRORS
}

// LITERALINCLUDE END: MODULE SET DEVICE HELPER

PyObject* _exchangeDevice(PyObject* self, PyObject* arg) {
  HANDLE_TH_ERRORS
  TORCH_CHECK(THPUtils_checkLong(arg), "invalid argument to exchangeDevice");
  auto device_index = THPUtils_unpackDeviceIndex(arg);
  if (device_index < 0) {
    return THPUtils_packInt32(-1);
  }

  torch::utils::device_lazy_init(at::kPrivateUse1);
  auto current_device = c10::spel::ExchangeDevice(device_index);

  return THPUtils_packDeviceIndex(current_device);
  END_HANDLE_TH_ERRORS
}

PyObject* _getDevice(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  torch::utils::device_lazy_init(at::kPrivateUse1);
  auto device = static_cast<int32_t>(c10::spel::current_device());
  return THPUtils_packInt32(device);
  END_HANDLE_TH_ERRORS
}

PyObject* _getDeviceCount(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  torch::utils::register_fork_handler_for_device_init(at::kPrivateUse1);
  return THPUtils_packUInt64(c10::spel::device_count());
  END_HANDLE_TH_ERRORS
}

PyObject* _getSpelBackendName(PyObject* self, PyObject* arg) {
  HANDLE_TH_ERRORS
  TORCH_CHECK(
      THPUtils_checkLong(arg), "invalid argument to getSpelBackendName");
  auto device_index = THPUtils_unpackDeviceIndex(arg);
  torch::utils::device_lazy_init(at::kPrivateUse1);

  auto backend_name = c10::spel::get_spel_backend_name(device_index);
  return PyUnicode_FromString(backend_name.c_str());
  END_HANDLE_TH_ERRORS
}

PyObject* _getBackendMapping(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  torch::utils::device_lazy_init(at::kPrivateUse1);

  auto device_count = static_cast<int>(c10::spel::device_count());
  PyObject* mapping = PyDict_New();
  TORCH_CHECK(mapping != nullptr, "Failed to create Python dict");

  for (int i = 0; i < device_count; i++) {
    auto backend_name =
        c10::spel::get_spel_backend_name(static_cast<c10::DeviceIndex>(i));
    PyObject* key = PyLong_FromLong(i);
    PyObject* value = PyUnicode_FromString(backend_name.c_str());
    TORCH_CHECK(
        key != nullptr && value != nullptr,
        "Failed to create dict key or value");
    int ret = PyDict_SetItem(mapping, key, value);
    Py_DECREF(key);
    Py_DECREF(value);
    TORCH_CHECK(ret == 0, "Failed to add item to backend mapping dict");
  }

  return mapping;
  END_HANDLE_TH_ERRORS
}

PyObject* _getCopyStats(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  auto stats = c10::spel::get_copy_stats();
  PyObject* d = PyDict_New();
  TORCH_CHECK(d != nullptr, "Failed to create dict");
  auto set = [&](const char* key, int64_t val) {
    PyObject* v = PyLong_FromLongLong(val);
    TORCH_CHECK(v != nullptr, "Failed to create value");
    PyDict_SetItemString(d, key, v);
    Py_DECREF(v);
  };
  set("h2d_count", stats.h2d_count);
  set("d2h_count", stats.d2h_count);
  set("d2d_count", stats.d2d_count);
  set("h2d_bytes", stats.h2d_bytes);
  set("d2h_bytes", stats.d2h_bytes);
  set("d2d_bytes", stats.d2d_bytes);
  return d;
  END_HANDLE_TH_ERRORS
}

PyObject* _resetCopyStats(PyObject* self, PyObject* noargs) {
  HANDLE_TH_ERRORS
  c10::spel::reset_copy_stats();
  Py_RETURN_NONE;
  END_HANDLE_TH_ERRORS
}

PyObject* _setProfilingEnabled(PyObject* self, PyObject* arg) {
  HANDLE_TH_ERRORS
  TORCH_CHECK(
      PyBool_Check(arg), "_set_profiling_enabled expects a bool argument");
  torch::utils::device_lazy_init(at::kPrivateUse1);
  c10::spel::set_profiling_enabled(arg == Py_True);

  Py_RETURN_NONE;
  END_HANDLE_TH_ERRORS
}

// LITERALINCLUDE START: SPEL MODULE METHODS
static PyMethodDef methods[] = {
    {"_init", _initExtension, METH_NOARGS, nullptr},
    {"_isInBadFork", _isInBadFork, METH_NOARGS, nullptr},
    {"_get_default_generator", _getDefaultGenerator, METH_O, nullptr},
    {"_get_device", _getDevice, METH_NOARGS, nullptr},
    {"_set_device", _setDevice, METH_O, nullptr},
    {"_exchangeDevice", _exchangeDevice, METH_O, nullptr},
    {"_get_device_count", _getDeviceCount, METH_NOARGS, nullptr},
    {"_get_backend_name", _getSpelBackendName, METH_O, nullptr},
    {"_get_backend_mapping", _getBackendMapping, METH_NOARGS, nullptr},
    {"_set_profiling_enabled", _setProfilingEnabled, METH_O, nullptr},
    {"_get_copy_stats", _getCopyStats, METH_NOARGS, nullptr},
    {"_reset_copy_stats", _resetCopyStats, METH_NOARGS, nullptr},
    {nullptr, nullptr, 0, nullptr}};
// LITERALINCLUDE END: SPEL MODULE METHODS
/*
 * When ASAN is enabled, PyTorch modifies the dlopen flag during import,
 * causing all global and weak symbols in _C.so and its dependent libraries
 * to be exposed to the global symbol scope, which in turn causes
 * subsequent symbols with the same name in other libraries to be intercepted.
 * Therefore, it cannot be named initModule here, otherwise initModule
 * in torch/csrc/Module.cpp will be called, resulting in failure.
 */
extern "C" SPEL_EXPORT PyObject* initSpelModule(void) {
  // Initialize all backends by calling their descriptor getter functions
  ::spel::initialize();
  static struct PyModuleDef spel_C_module = {
      PyModuleDef_HEAD_INIT, "torch_spel._C", nullptr, -1, methods};
  PyObject* mod = PyModule_Create(&spel_C_module);

  return mod;
}
