#include "stretch.h"

#include <algorithm>
#include <cmath>

#include "rubberband/RubberBandStretcher.h"

namespace sloreba {

bool gShortWindow = true;

namespace {

using RubberBand::RubberBandStretcher;

class Plain final : public Stretch {
public:
    void set(const Params &) override {}
    void prime(const float *, const float *, int) override {}
    int primeLength() const override { return 0; }
    void feed(const float *l, const float *r, int n, Stereo &out) override { out.append(l, r, n); }
    void finish(Stereo &) override {}
};

// Tape or vinyl style: a windowed-sinc low-pass read at the speed's own steps.
class Tape final : public Stretch {
public:
    Tape() { table(1.0); }

    void set(const Params &p) override {
        rate_ = p.speed;
        table(std::max(rate_, 1.0));
    }

    int primeLength() const override { return kMostHalf; }

    void prime(const float *l, const float *r, int n) override {
        seen_.clear();
        if (n < kMostHalf) seen_.silence(kMostHalf - n);
        seen_.append(l, r, n);
        at_ = seen_.size();
        primed_ = true;
    }

    void feed(const float *l, const float *r, int n, Stereo &out) override {
        if (!primed_) prime(nullptr, nullptr, 0);
        seen_.append(l, r, n);
        run(out, seen_.size());
    }

    void finish(Stereo &out) override {
        if (!primed_) return;
        const int end = seen_.size();
        seen_.silence(kMostHalf + 1);
        run(out, end + half_);                   // stop where the song does
    }

private:
    static constexpr int kHalfTaps = 16, kPhases = 512, kMostHalf = 40;

    void table(double rate) {
        if (rate == tableRate_) return;
        tableRate_ = rate;
        const double cutoff = 0.97 / rate;
        half_ = std::min(static_cast<int>(std::ceil(kHalfTaps / cutoff)), kMostHalf);
        const int taps = 2 * half_;
        rows_.resize(static_cast<size_t>(kPhases + 1) * taps);
        for (int p = 0; p <= kPhases; p++) {
            float *row = &rows_[static_cast<size_t>(p) * taps];
            double sum = 0;
            for (int i = 0; i < taps; i++) {
                const double x = i - half_ + 1 - static_cast<double>(p) / kPhases;
                const double window = 0.42 + 0.5 * std::cos(M_PI * x / half_) + 0.08 * std::cos(2 * M_PI * x / half_);
                const double y = cutoff * x;
                const double v = (std::fabs(y) < 1e-12 ? 1.0 : std::sin(M_PI * y) / (M_PI * y)) * window;
                row[i] = static_cast<float>(v);
                sum += v;
            }
            for (int i = 0; i < taps; i++) row[i] = static_cast<float>(row[i] / sum);
        }
    }

    void run(Stereo &out, int until) {
        const int taps = 2 * half_;
        const float *l = seen_.ch[0].data(), *r = seen_.ch[1].data();
        while (true) {
            const int whole = static_cast<int>(at_);
            if (whole + half_ >= until) break;
            const float phase = static_cast<float>((at_ - whole) * kPhases);
            const int row = static_cast<int>(phase);
            const float between = phase - static_cast<float>(row);
            const float *a = &rows_[static_cast<size_t>(row) * taps], *b = a + taps;
            const float *x = l + whole - half_ + 1, *y = r + whole - half_ + 1;
            float sumL = 0, sumR = 0;
            for (int i = 0; i < taps; i++) {
                const float k = a[i] + (b[i] - a[i]) * between;
                sumL += x[i] * k;
                sumR += y[i] * k;
            }
            out.ch[0].push_back(sumL);
            out.ch[1].push_back(sumR);
            at_ += rate_;
        }
        const int spare = static_cast<int>(at_) - kMostHalf;
        if (spare > 4096) {
            seen_.dropFront(spare);
            at_ -= spare;
        }
    }

    double rate_ = 1.0, tableRate_ = 0;
    int half_ = 0;
    std::vector<float> rows_;
    Stereo seen_;
    double at_ = 0;                              // the next place to read, in seen_
    bool primed_ = false;
};

class Rubber final : public Stretch {
public:
    Rubber(int sampleRate, bool tape)
        : tape_(tape ? std::make_unique<Tape>() : nullptr),
          band_(sampleRate, 2,
                RubberBandStretcher::OptionProcessRealTime | RubberBandStretcher::OptionEngineFiner |
                    RubberBandStretcher::OptionChannelsTogether | RubberBandStretcher::OptionPitchHighConsistency |
                    (gShortWindow ? RubberBandStretcher::OptionWindowShort : RubberBandStretcher::OptionWindowStandard)) {
        band_.setMaxProcessSize(kBlock);
    }

    void set(const Params &p) override {
        if (tape_) tape_->set(p);
        const double ratio = tape_ ? 1.0 : 1.0 / p.speed, scale = std::pow(2.0, p.pitch / 12.0);
        if (ratio != band_.getTimeRatio()) band_.setTimeRatio(ratio);
        if (scale != band_.getPitchScale()) band_.setPitchScale(scale);
        ratio_ = ratio;
    }

    int primeLength() const override { return 4096; }

    void prime(const float *l, const float *r, int n) override {
        const int pad = static_cast<int>(band_.getPreferredStartPad());
        if (tape_) tape_->prime(l, r, n);
        Stereo before;
        const int have = tape_ ? 0 : std::min(n, pad);       // the tape's own output is not known here
        before.silence(pad - have);
        before.append(l + (n - have), r + (n - have), have);
        push(before.ch[0].data(), before.ch[1].data(), pad, false);
        drop_ = static_cast<int>(band_.getStartDelay());
        primed_ = true;
    }

    void feed(const float *l, const float *r, int n, Stereo &out) override {
        if (!primed_) prime(nullptr, nullptr, 0);
        if (tape_) {
            slowed_.clear();
            tape_->feed(l, r, n, slowed_);
            l = slowed_.ch[0].data();
            r = slowed_.ch[1].data();
            n = slowed_.size();
        }
        inside_ += n;
        for (int i = 0; i < n; i += kBlock) {
            push(l + i, r + i, std::min(kBlock, n - i), false);
            pull(out);
        }
    }

    void finish(Stereo &out) override {
        if (!primed_) return;
        slowed_.clear();
        if (tape_) tape_->finish(slowed_);
        inside_ += slowed_.size();
        push(slowed_.ch[0].data(), slowed_.ch[1].data(), slowed_.size(), true);
        const int before = out.size(), more = std::max(0, static_cast<int>(std::lround(inside_ * ratio_)));
        pull(out);                               // what comes after that is only silence
        for (auto &c : out.ch) c.resize(std::min(c.size(), static_cast<size_t>(before + more)));
    }

private:
    static constexpr int kBlock = 1024;

    void push(const float *l, const float *r, int n, bool last) {
        const float none = 0;
        for (int i = 0; i == 0 || i < n; i += kBlock) {
            const float *in[2] = {n ? l + i : &none, n ? r + i : &none};
            const int part = std::min(kBlock, n - i);
            band_.process(in, static_cast<size_t>(std::max(part, 0)), last && i + kBlock >= n);
        }
    }

    void pull(Stereo &out) {
        int ready;
        while ((ready = band_.available()) > 0) {
            const int n = std::min(ready, kBlock);
            float *to[2] = {taken_[0], taken_[1]};
            const int got = static_cast<int>(band_.retrieve(to, static_cast<size_t>(n)));
            if (got <= 0) break;
            const int skip = std::min(drop_, got);
            drop_ -= skip;
            out.append(taken_[0] + skip, taken_[1] + skip, got - skip);
            inside_ -= (got - skip) / ratio_;
        }
    }

    std::unique_ptr<Tape> tape_;
    RubberBandStretcher band_;
    Stereo slowed_;
    float taken_[2][kBlock]{};
    int drop_ = 0;
    double ratio_ = 1, inside_ = 0;              // frames that went in and still have to come out
    bool primed_ = false;
};

}  // namespace

std::unique_ptr<Stretch> makePlain() { return std::make_unique<Plain>(); }
std::unique_ptr<Stretch> makeTape() { return std::make_unique<Tape>(); }
std::unique_ptr<Stretch> makeRubber(int sampleRate, bool tape) { return std::make_unique<Rubber>(sampleRate, tape); }

}  // namespace sloreba
