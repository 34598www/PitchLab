// smstretch.h - C API for Signalsmith Stretch (MIT) real-time time-stretch / pitch-shift
//
// Built for the Windows port of a "speed changer" style player.
// speed: 1.0 = original, 2.0 = twice as fast (output is half the length)
// semitones: pitch transpose, +12 = one octave up
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

#ifdef _WIN32
#  ifdef SMSTRETCH_BUILD
#    define SMSTRETCH_API __declspec(dllexport)
#  else
#    define SMSTRETCH_API __declspec(dllimport)
#  endif
#else
#  define SMSTRETCH_API __attribute__((visibility("default")))
#endif

typedef void* SmStretch;

// Create a stretcher for `channels` interleaved (de-interleaved float**) audio.
SMSTRETCH_API SmStretch smstretch_create(int channels, int sample_rate);

SMSTRETCH_API void smstretch_destroy(SmStretch h);

// Clear internal buffers (call on seek).
SMSTRETCH_API void smstretch_reset(SmStretch h);

// Pitch transpose in semitones. The handle is not internally synchronized;
// call this from the same thread that calls smstretch_process().
SMSTRETCH_API void smstretch_set_transpose(SmStretch h, float semitones);

// Playback speed factor (0.05 .. 20.0). Same-thread requirement as
// smstretch_set_transpose.
SMSTRETCH_API void smstretch_set_speed(SmStretch h, float speed);

// Latency in frames, as reported by the library.
SMSTRETCH_API int smstretch_input_latency(SmStretch h);
SMSTRETCH_API int smstretch_output_latency(SmStretch h);

// Prime the pipeline after create/reset: pushes `frames` silent frames through.
SMSTRETCH_API void smstretch_prime(SmStretch h, int frames);

// Process `in_frames` frames from de-interleaved input and write up to `out_max`
// frames into output. Returns the number of output frames produced.
SMSTRETCH_API int smstretch_process(SmStretch h,
                                    const float* const* in, int in_frames,
                                    float* const* out, int out_max);

#ifdef __cplusplus
}
#endif
