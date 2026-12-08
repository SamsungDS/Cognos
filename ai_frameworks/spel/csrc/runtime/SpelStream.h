#pragma once

#include <include/openreg.h>

#include "SpelException.h"
#include "SpelFunctions.h"

#include <c10/core/DeviceGuard.h>
#include <c10/core/Stream.h>
#include <c10/util/Exception.h>

namespace c10::spel {

// Derive compile-time priority count from shared spel backend constant.
static constexpr int max_compile_time_stream_priorities = 2;

class SpelStream {
 public:
  enum Unchecked { UNCHECKED };

  explicit SpelStream(Stream stream) : stream_(stream) {
    TORCH_CHECK(stream_.device_type() == DeviceType::PrivateUse1);
  }

  explicit SpelStream(Unchecked, Stream stream) : stream_(stream) {}

  friend bool operator==(const SpelStream& l, const SpelStream& r) {
    return l.unwrap() == r.unwrap();
  }

  friend bool operator!=(const SpelStream& l, const SpelStream& r) {
    return l.unwrap() != r.unwrap();
  }

  friend std::ostream& operator<<(std::ostream& stream, const SpelStream& s) {
    return stream << s.unwrap();
  }

  operator orStream_t() const {
    return stream();
  }

  operator Stream() const {
    return unwrap();
  }

  DeviceType device_type() const {
    return DeviceType::PrivateUse1;
  }

  DeviceIndex device_index() const {
    return stream_.device_index();
  }

  Device device() const {
    return Device(DeviceType::PrivateUse1, device_index());
  }

  StreamId id() const {
    return stream_.id();
  }

  bool query() const {
    DeviceGuard guard{stream_.device()};

    if (orStreamQuery(stream()) == orSuccess) {
      return true;
    }

    return false;
  }

  void synchronize() const {
    DeviceGuard guard{stream_.device()};
    SPEL_CHECK(orStreamSynchronize(stream()));
  }

  int priority() const {
    DeviceGuard guard{stream_.device()};
    int priority = 0;
    SPEL_CHECK(orStreamGetPriority(stream(), &priority));
    return priority;
  }

  orStream_t stream() const;

  Stream unwrap() const {
    return stream_;
  }

  struct c10::StreamData3 pack3() const {
    return stream_.pack3();
  }

  static SpelStream unpack3(
      StreamId stream_id,
      DeviceIndex device_index,
      DeviceType device_type) {
    return SpelStream(Stream::unpack3(stream_id, device_index, device_type));
  }

 private:
  Stream stream_;
};

/*
 * Get a stream from the pool in a round-robin fashion.
 *
 * You can request a stream from the highest priority pool by setting
 * isHighPriority to true for a specific device.
 */
SPEL_EXPORT SpelStream
getStreamFromPool(const bool isHighPriority = false, DeviceIndex device = -1);

/*
 * Get a stream from the pool in a round-robin fashion.
 *
 * You can request a stream by setting a priority value for a specific device.
 * The priority number lower, the priority higher.
 */
SPEL_EXPORT SpelStream
getStreamFromPool(const int priority, DeviceIndex device = -1);

/*
 * Get a SpelStream from a externally allocated one.
 *
 * This is mainly for interoperability with different libraries where we
 * want to operate on a non-torch allocated stream for data exchange or similar
 * purposes
 */
SPEL_EXPORT SpelStream
getStreamFromExternal(orStream_t ext_stream, DeviceIndex device_index);

/*
 * Get the default Spel stream, for the passed Spel device, or for the
 * current device if no device index is passed.
 */
SPEL_EXPORT SpelStream
getDefaultSpelStream(DeviceIndex device_index = -1);

/*
 * Get the current Spel stream, for the passed Spel device, or for the
 * current device if no device index is passed.
 */
SPEL_EXPORT SpelStream
getCurrentSpelStream(DeviceIndex device_index = -1);

/*
 * Set the current stream on the device of the passed in stream to be the passed
 * in stream.
 */
SPEL_EXPORT void setCurrentSpelStream(SpelStream stream);

SPEL_EXPORT std::ostream& operator<<(
    std::ostream& stream,
    const SpelStream& s);

} // namespace c10::spel

namespace std {
template <>
struct hash<c10::spel::SpelStream> {
  size_t operator()(c10::spel::SpelStream s) const noexcept {
    return std::hash<c10::Stream>{}(s.unwrap());
  }
};
} // namespace std
