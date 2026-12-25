// Runs on the phone itself, without the app. See android/tools/engine_test.py.
//
//   engine_test sound IN OUT RATE speed pitch keep reverb bass underwater telephone eightd
//                                     a raw 16-bit stereo file through the engine
//   engine_test cost IN RATE          how much of one processor core each kind of sound needs
//   engine_test check                 things that must always hold
#include <time.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "../../main/cpp/engine.h"
#include "../../main/cpp/stretch.h"

using namespace sloreba;
using Sound = std::vector<int16_t>;

static double busy() {
    timespec t{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return static_cast<double>(t.tv_sec) + static_cast<double>(t.tv_nsec) * 1e-9;
}

static Sound load(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) exit(2);
    fseek(f, 0, SEEK_END);
    Sound x(static_cast<size_t>(ftell(f)) / 2);
    rewind(f);
    if (fread(x.data(), 2, x.size(), f) != x.size()) exit(2);
    fclose(f);
    return x;
}

static void take(Engine &e, Sound &out) {
    const size_t from = out.size();
    out.resize(from + 2 * static_cast<size_t>(e.available()));
    e.read(out.data() + from, e.available());
}

constexpr int kPart = 1152;                      // what an MP3 decoder hands over at a time

static Sound run(Engine &e, const Sound &in, float ring = 2.5f) {
    Sound out;
    const int n = static_cast<int>(in.size() / 2);
    for (int i = 0; i < n; i += kPart) {
        e.feed(in.data() + 2 * i, std::min(kPart, n - i), 2);
        take(e, out);
    }
    e.finish(ring);
    take(e, out);
    return out;
}

static Params params(float speed, float pitch, bool keep, float reverb, float bass, bool u = false, bool t = false,
                     bool d = false) {
    Params p;
    p.speed = speed, p.pitch = pitch, p.keepPitch = keep, p.reverb = reverb, p.bass = bass;
    p.underwater = u, p.telephone = t, p.eightD = d;
    return p;
}

static int cost(const char *path, int rate) {
    const Sound in = load(path);
    struct Case { const char *name; Params p; bool shortWindow; };
    const Case cases[] = {
        {"no effects", params(1, 0, true, 0, 0), true},
        {"reverb and bass only", params(1, 0, true, 0.4f, 0.27f), true},
        {"vinyl slowed + reverb", params(0.85f, 0, false, 0.4f, 0.27f), true},
        {"slowed + reverb, light mode", params(0.85f, 0, true, 0.4f, 0.27f), true},
        {"slowed + reverb, full mode", params(0.85f, 0, true, 0.4f, 0.27f), false},
        {"nightcore, light mode", params(1.3f, 5, true, 0, 0), true},
        {"nightcore, full mode", params(1.3f, 5, true, 0, 0), false},
        {"everything on, light mode", params(0.75f, 2, true, 1, 1, true, true, true), true},
    };
    for (const Case &c : cases) {
        gShortWindow = c.shortWindow;
        Engine e(rate);
        e.set(c.p);
        Sound out;
        const int n = static_cast<int>(in.size() / 2);
        double worst = 0, total = 0;
        for (int i = 0; i < n; i += kPart) {
            const double from = busy();
            e.feed(in.data() + 2 * i, std::min(kPart, n - i), 2);
            const double took = busy() - from;
            worst = std::max(worst, took), total += took;
            take(e, out);
        }
        const double seconds = static_cast<double>(out.size()) / 2 / rate;
        printf("%-30s %6.2f %% of a core   longest step %5.1f ms\n", c.name, 100 * total / seconds, worst * 1000);
        fflush(stdout);
    }
    return 0;
}

static int failed = 0;
static void expect(bool ok, const char *what, double value = 0) {
    printf("%s  %s  (%g)\n", ok ? "ok    " : "FAILED", what, value);
    if (!ok) failed++;
}

static Sound tone(int rate, double seconds, double hz, double loud) {
    Sound x;
    for (int i = 0; i < static_cast<int>(rate * seconds); i++) {
        const auto v = static_cast<int16_t>(std::lrint(loud * 32767 * std::sin(2 * M_PI * hz * i / rate)));
        x.push_back(v), x.push_back(v);
    }
    return x;
}

// The largest step from one sample to the next: a click or a gap in a tone is a large one.
static int jump(const Sound &x, size_t from, size_t to) {
    int most = 0;
    for (size_t i = 2 * from + 2; i < 2 * to && i < x.size(); i += 2) most = std::max(most, std::abs(x[i] - x[i - 2]));
    return most;
}

static double level(const Sound &x, size_t from, size_t n) {
    double sum = 0;
    for (size_t i = from; i < from + n; i++) sum += static_cast<double>(x[2 * i]) * x[2 * i];
    return std::sqrt(sum / static_cast<double>(n));
}

static int check() {
    const int rate = 44100;
    const Sound in = tone(rate, 6, 220, 0.5);
    const int smooth = jump(in, 0, in.size() / 2);
    {
        Engine e(rate);
        e.set(params(1, 0, true, 0, 0));
        const Sound out = run(e, in);
        expect(out.size() == in.size(), "no effects: exactly as long as the song", double(out.size()) - double(in.size()));
        expect(std::equal(out.begin() + 1000, out.end(), in.begin() + 1000), "no effects: every sample the same");
        expect(e.idle(), "no effects: nothing to do");
    }
    for (float speed : {0.5f, 0.75f, 0.85f, 1.3f, 2.0f}) {
        for (bool keep : {true, false}) {
            Engine e(rate);
            e.set(params(speed, 0, keep, 0, 0));
            const Sound out = run(e, in);
            const double off = static_cast<double>(out.size()) / 2 - static_cast<double>(in.size()) / 2 / speed;
            char what[80];
            snprintf(what, sizeof what, "speed %.2f, %s: as long as it should be", speed, keep ? "same key" : "vinyl");
            expect(std::fabs(off) < 1500, what, off);
        }
    }
    {   // songs that follow each other: nothing may be missing in between
        Engine e(rate);
        e.set(params(0.85f, 0, true, 0, 0));
        Sound out;
        const int n = static_cast<int>(in.size() / 2);
        for (int song = 0; song < 2; song++) {                 // the tone fits: 6 s of 220 Hz end where they began
            for (int i = 0; i < n; i += kPart) e.feed(in.data() + 2 * i, std::min(kPart, n - i), 2), take(e, out);
        }
        const auto middle = static_cast<size_t>(n / 0.85);
        const double usual = level(out, middle / 2, 2048);
        double least = 1e9;
        for (size_t i = middle - 8000; i < middle + 8000; i += 256) least = std::min(least, level(out, i, 512));
        expect(least > 0.8 * usual, "from song to song: no gap", least / usual);
        expect(jump(out, middle - 8000, middle + 8000) < 2 * smooth, "from song to song: no click",
               jump(out, middle - 8000, middle + 8000));
    }
    {   // every setting changed while it plays
        Engine e(rate);
        const Params steps[] = {
            params(1, 0, true, 0, 0), params(0.85f, 0, true, 0, 0), params(0.85f, 0, false, 0, 0),
            params(1.2f, 0, false, 0, 0), params(1.2f, 0, true, 0, 0), params(0.8f, 3, false, 0, 0),
            params(1, 0, true, 0, 0), params(0.7f, 0, true, 0, 0.5f), params(1, 0, true, 0, 0),
        };
        const Sound song = tone(rate, 18, 220, 0.4);
        Sound out;
        const int n = static_cast<int>(song.size() / 2);
        std::vector<size_t> seams;
        size_t step = 0;
        for (int i = 0; i < n; i += kPart) {
            const size_t now = std::min<size_t>(static_cast<size_t>(i) / (2 * rate), std::size(steps) - 1);
            if (now != step || i == 0) step = now, e.set(steps[step]), seams.push_back(out.size() / 2);
            e.feed(song.data() + 2 * i, std::min(kPart, n - i), 2);
            take(e, out);
        }
        for (size_t i = 0; i < seams.size(); i++) {
            const size_t end = i + 1 < seams.size() ? seams[i + 1] : out.size() / 2;
            const int most = jump(out, std::max<size_t>(seams[i], 1000), end);
            size_t where = seams[i];
            for (size_t k = seams[i] + 1; k < end; k++) if (std::abs(out[2 * k] - out[2 * k - 2]) == most) { where = k; break; }
            printf("          step %zu: largest jump %d, %zu frames in\n", i, most, where - seams[i]);
        }
        const double usual = level(out, 20000, 8192);
        double least = 1e9;
        for (size_t i = 20000; i + 4096 < out.size() / 2; i += 512) least = std::min(least, level(out, i, 1024));
        expect(least > 0.12 * usual, "changing settings: no silence", least / usual);
        expect(jump(out, 1000, out.size() / 2) < 5 * smooth, "changing settings: no clicks", jump(out, 1000, out.size() / 2));
    }
    {   // as loud as can be
        Engine e(rate);
        e.set(params(0.8f, 0, true, 1, 1));
        const Sound out = run(e, tone(rate, 4, 60, 1.0));
        int most = 0;
        for (int16_t v : out) most = std::max(most, std::abs(static_cast<int>(v)));
        expect(most <= static_cast<int>(0.98 * 32768), "loudest settings: never over the ceiling", most / 32768.0);
        expect(out.size() / 2 > static_cast<size_t>(4 / 0.8 * rate + rate / 4), "the reverb rings on after the song");
    }
    {   // a mono song, and after a jump
        Engine e(rate);
        e.set(params(1, 0, true, 0, 0));
        std::vector<int16_t> mono(5000, 1000);
        e.feed(mono.data(), 5000, 1);
        e.reset();
        e.feed(mono.data(), 5000, 1);
        e.finish(0);
        expect(e.available() == 5000, "after a jump: starts afresh", e.available());
        expect(e.inside() == 0, "all of it came out", e.inside());
    }
    printf(failed ? "%d FAILED\n" : "all fine\n", failed);
    return failed ? 1 : 0;
}

int main(int argc, char **argv) {
    const std::string what = argc > 1 ? argv[1] : "check";
    if (what == "check") return check();
    if (what == "cost" && argc == 4) return cost(argv[2], atoi(argv[3]));
    if (what == "sound" && argc == 13) {
        Engine e(atoi(argv[4]));
        const auto v = [&](int i) { return static_cast<float>(atof(argv[i])); };
        e.set(params(v(5), v(6), v(7) > 0, v(8), v(9), v(10) > 0, v(11) > 0, v(12) > 0));
        const Sound out = run(e, load(argv[2]));
        FILE *f = fopen(argv[3], "wb");
        if (!f) return 2;
        fwrite(out.data(), 2, out.size(), f);
        fclose(f);
        return 0;
    }
    return 2;
}
