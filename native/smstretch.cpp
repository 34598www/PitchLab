// smstretch.cpp - C API wrapper around Signalsmith Stretch (MIT, header-only).
#define SMSTRETCH_BUILD
#include "smstretch.h"

#include <algorithm>
#include <cmath>
#include <vector>

#include "signalsmith-stretch.h"

namespace {
constexpr float kMinSpeed = 0.05f;
constexpr float kMaxSpeed = 20.0f;

struct StretchImpl {
    signalsmith::stretch::SignalsmithStretch<float> stretch;
    int channels = 2;
    int sample_rate = 48000;

    float speed = 1.0f;            // playback speed factor
    float semitones = 0.0f;
    double frame_accumulator = 0.0; // fractional output frames owed

    std::vector<std::vector<float>> silent_in;
    std::vector<const float*> silent_ptr;

    explicit StretchImpl(int ch, int sr) : channels(ch), sample_rate(sr) {
        stretch.presetDefault(channels, static_cast<float>(sample_rate));
    }

    void sync_pitch() {
        stretch.setTransposeSemitones(semitones);
    }

    int produce(const float* const* in, int in_frames, float* const* out, int out_max) {
        if (in_frames <= 0 || out_max <= 0) return 0;

        // How many output frames we owe for this input block, carrying the
        // fractional remainder so the average ratio stays exact.
        const double ratio = 1.0 / static_cast<double>(speed); // out / in
        frame_accumulator += in_frames * ratio;
        int out_frames = static_cast<int>(std::floor(frame_accumulator));
        if (out_frames > out_max) out_frames = out_max;
        frame_accumulator -= out_frames;

        if (out_frames <= 0) return 0;
        stretch.process(in, in_frames, out, out_frames);
        return out_frames;
    }
};
} // namespace

extern "C" {

SMSTRETCH_API SmStretch smstretch_create(int channels, int sample_rate) {
    if (channels < 1) channels = 1;
    if (channels > 8) channels = 8;
    if (sample_rate < 8000) sample_rate = 8000;
    if (sample_rate > 192000) sample_rate = 192000;
    auto* impl = new StretchImpl(channels, sample_rate);
    impl->sync_pitch();
    return impl;
}

SMSTRETCH_API void smstretch_destroy(SmStretch h) {
    delete static_cast<StretchImpl*>(h);
}

SMSTRETCH_API void smstretch_reset(SmStretch h) {
    auto* impl = static_cast<StretchImpl*>(h);
    if (!impl) return;
    impl->stretch.reset();
    impl->frame_accumulator = 0.0;
}

SMSTRETCH_API void smstretch_set_transpose(SmStretch h, float semitones) {
    auto* impl = static_cast<StretchImpl*>(h);
    if (!impl) return;
    impl->semitones = semitones;
    impl->sync_pitch();
}

SMSTRETCH_API void smstretch_set_speed(SmStretch h, float speed) {
    auto* impl = static_cast<StretchImpl*>(h);
    if (!impl) return;
    impl->speed = std::clamp(speed, kMinSpeed, kMaxSpeed);
}

SMSTRETCH_API int smstretch_input_latency(SmStretch h) {
    auto* impl = static_cast<StretchImpl*>(h);
    return impl ? impl->stretch.inputLatency() : 0;
}

SMSTRETCH_API int smstretch_output_latency(SmStretch h) {
    auto* impl = static_cast<StretchImpl*>(h);
    return impl ? impl->stretch.outputLatency() : 0;
}

SMSTRETCH_API void smstretch_prime(SmStretch h, int frames) {
    auto* impl = static_cast<StretchImpl*>(h);
    if (!impl || frames <= 0) return;

    const int ch = impl->channels;
    impl->silent_in.assign(ch, std::vector<float>(frames, 0.0f));
    impl->silent_ptr.resize(ch);
    for (int c = 0; c < ch; ++c) impl->silent_ptr[c] = impl->silent_in[c].data();

    std::vector<std::vector<float>> scratch(ch, std::vector<float>(frames + 64, 0.0f));
    std::vector<float*> scratch_ptr(ch);
    for (int c = 0; c < ch; ++c) scratch_ptr[c] = scratch[c].data();

    impl->stretch.process(impl->silent_ptr.data(), frames, scratch_ptr.data(), frames);
}

SMSTRETCH_API int smstretch_process(SmStretch h,
                                    const float* const* in, int in_frames,
                                    float* const* out, int out_max) {
    auto* impl = static_cast<StretchImpl*>(h);
    if (!impl) return 0;
    return impl->produce(in, in_frames, out, out_max);
}

} // extern "C"
