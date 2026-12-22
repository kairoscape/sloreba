// Sloreba's filters: a row of second-order sections, run in place (transposed direct form II).
// Python can't do this fast enough, because every sample depends on the one before it.
// Built by tools/build_rubberband.py, used by src/biquads.py.
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif

// sos: sections x [b0 b1 b2 1 a1 a2].  x: channels x frames.  state: channels x sections x 2.
EXPORT void sloreba_biquads(const double *sos, int sections, double *x, int channels, int frames, double *state)
{
    for (int c = 0; c < channels; c++, x += frames) {
        for (int s = 0; s < sections; s++, state += 2) {
            const double *k = sos + 6 * s;
            double z0 = state[0], z1 = state[1];
            for (int i = 0; i < frames; i++) {
                const double in = x[i], out = k[0] * in + z0;
                z0 = k[1] * in - k[4] * out + z1;
                z1 = k[2] * in - k[5] * out;
                x[i] = out;
            }
            state[0] = z0;
            state[1] = z1;
        }
    }
}
