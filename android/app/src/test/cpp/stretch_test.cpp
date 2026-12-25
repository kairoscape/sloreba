// Speed and pitch alone, for tools/stretch_test.py: stretch_test IN.raw OUT.f32 SPEED PITCH
// Prints how much of one processor core it needs, and writes the sound as floats, before anything rounds it.
#include <time.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "../../main/cpp/stretch.h"

using namespace sloreba;

static double busy() {
    timespec t{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return static_cast<double>(t.tv_sec) + static_cast<double>(t.tv_nsec) * 1e-9;
}

int main(int argc, char **argv) {
    if (argc != 5) return 2;
    FILE *in = fopen(argv[1], "rb"), *to = fopen(argv[2], "wb");
    if (!in || !to) return 2;
    auto stretch = makeRubber(44100, false);
    Params p;
    p.speed = static_cast<float>(atof(argv[3])), p.pitch = static_cast<float>(atof(argv[4]));
    stretch->set(p);
    Stereo out;
    double total = 0, longest = 0, frames = 0;
    const auto timed = [&](auto what) {
        const double from = busy();
        what();
        const double took = busy() - from;
        total += took, longest = std::max(longest, took), frames += out.size();
        for (int i = 0; i < out.size(); i++) {
            const float both[2] = {out.ch[0][static_cast<size_t>(i)], out.ch[1][static_cast<size_t>(i)]};
            fwrite(both, sizeof(float), 2, to);
        }
        out.clear();
    };
    int16_t part[2 * 1152];
    float l[1152], r[1152];
    while (const int n = static_cast<int>(fread(part, 4, 1152, in))) {
        for (int i = 0; i < n; i++) l[i] = part[2 * i] / 32768.f, r[i] = part[2 * i + 1] / 32768.f;
        timed([&] { stretch->feed(l, r, n, out); });
    }
    timed([&] { stretch->finish(out); });
    fclose(to);
    printf("%.2f %% of a core, longest step %.1f ms\n", 100 * total / (frames / 44100), longest * 1000);
    return 0;
}
