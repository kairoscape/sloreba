#include "engine.h"

#include <algorithm>
#include <cmath>

#include "effects.h"
#include "stretch.h"

namespace sloreba {
namespace {

constexpr int kFade = 1024;                      // frames from one way of stretching to the next
constexpr int kHistory = 16384;
constexpr float kQuiet = 0.000316f;              // -70 dB: the reverb has died away
constexpr double kStayStretched = 0.7;           // seconds at the song's own speed before Rubber Band goes

// Numbers too small to hear can make a processor very slow. While this lives, they are nought.
class NoTinyNumbers {
public:
#if defined(__aarch64__)
    NoTinyNumbers() {
        asm volatile("mrs %0, fpcr" : "=r"(before_));
        asm volatile("msr fpcr, %0" : : "r"(before_ | (1ull << 24)));
    }
    ~NoTinyNumbers() { asm volatile("msr fpcr, %0" : : "r"(before_)); }

private:
    uint64_t before_ = 0;
#else
    NoTinyNumbers() {}                           // 32-bit ARM's vector unit does this by itself
#endif
};

}  // namespace

Engine::Engine(int sampleRate)
    : sampleRate_(sampleRate), stretch_(makePlain()), effects_(std::make_unique<Effects>(sampleRate)) {
    reset();
}

Engine::~Engine() = default;

Engine::Kind Engine::kindOf(const Params &p) {
    const bool moved = std::fabs(p.speed - 1) > 1e-4f, pitched = std::fabs(p.pitch) > 1e-4f;
    if (p.keepPitch) return moved || pitched ? Kind::Rubber : Kind::Plain;
    if (pitched) return moved ? Kind::TapeRubber : Kind::Rubber;
    return moved ? Kind::Tape : Kind::Plain;
}

std::unique_ptr<Stretch> Engine::make(Kind kind) const {
    switch (kind) {
        case Kind::Tape: return makeTape();
        case Kind::Rubber: return makeRubber(sampleRate_, false);
        case Kind::TapeRubber: return makeRubber(sampleRate_, true);
        default: return makePlain();
    }
}

void Engine::set(const Params &p) {
    params_ = p;
    effects_->set(p, fed_ == 0);
    const Kind kind = kindOf(p);
    if (kind != Kind::Plain) plainFor_ = 0;
    if (fed_ == 0 && kind != kind_) {            // nothing was heard yet: no need to go over smoothly
        kind_ = kind;
        stretch_ = make(kind);
    }
    stretch_->set(p);
    if (old_) old_->set(p);
}

void Engine::reset() {
    kind_ = kindOf(params_);
    stretch_ = make(kind_);
    stretch_->set(params_);
    effects_->clear();
    effects_->set(params_, true);
    old_.reset();
    in_.clear(), made_.clear(), last_.clear(), fresh_.clear(), history_.clear();
    out_.clear();
    outRead_ = 0, faded_ = 0, plainFor_ = 0, rise_ = 0, fed_ = 0, position_ = 0;
    drop_ = effects_->delay();
}

bool Engine::idle() const { return kind_ == Kind::Plain && effects_->idle(); }

void Engine::remember(const float *l, const float *r, int n) {
    const int keep = std::min(n, kHistory);
    history_.append(l + n - keep, r + n - keep, keep);
    if (history_.size() > 2 * kHistory) history_.dropFront(history_.size() - kHistory);
}

// Go over to another way of stretching. The new one starts at the bit of the song that is about to come out,
// and for a moment both play.
void Engine::change(Kind kind) {
    const int back = std::min(std::max(static_cast<int>(std::lround(inside())), 0), history_.size());
    old_ = std::move(stretch_);
    kind_ = kind;
    stretch_ = make(kind);
    stretch_->set(params_);
    const int before = std::min(stretch_->primeLength(), history_.size() - back);
    const float *l = history_.ch[0].data() + history_.size() - back, *r = history_.ch[1].data() + history_.size() - back;
    stretch_->prime(l - before, r - before, before);
    last_.clear(), fresh_.clear();
    faded_ = 0;
    stretch_->feed(l, r, back, fresh_);
}

void Engine::blend(bool end) {
    const int n = std::min({last_.size(), fresh_.size(), kFade - faded_});
    made_.clear();
    made_.append(fresh_.ch[0].data(), fresh_.ch[1].data(), n);
    for (int c = 0; c < 2; c++) {
        for (int i = 0; i < n; i++) {
            const float up = static_cast<float>(faded_ + i + 1) / kFade;
            made_.ch[c][i] = last_.ch[c][i] * (1 - up) + made_.ch[c][i] * up;
        }
    }
    last_.dropFront(n), fresh_.dropFront(n);
    faded_ += n;
    emit(made_);
    if (faded_ >= kFade || end) {
        old_.reset();
        emit(fresh_);
        last_.clear(), fresh_.clear();
    }
}

void Engine::feed(const int16_t *in, int frames, int channels) {
    if (frames <= 0) return;
    const NoTinyNumbers guard;

    Kind wanted = kindOf(params_);
    if (wanted == Kind::Plain && kind_ != Kind::Plain) {      // a slider that only passes 1.00x changes nothing
        plainFor_ += frames;
        if (plainFor_ < kStayStretched * sampleRate_) wanted = kind_;
    }
    if (wanted != kind_ && !old_) change(wanted);

    in_.ch[0].resize(frames), in_.ch[1].resize(frames);
    float *l = in_.ch[0].data(), *r = in_.ch[1].data();
    constexpr float scale = 1 / 32768.f;
    if (channels == 1) {
        for (int i = 0; i < frames; i++) l[i] = r[i] = in[i] * scale;
    } else {
        for (int i = 0; i < frames; i++) l[i] = in[2 * i] * scale, r[i] = in[2 * i + 1] * scale;
    }
    fed_ += frames;
    remember(l, r, frames);
    if (old_) {
        old_->feed(l, r, frames, last_);
        stretch_->feed(l, r, frames, fresh_);
        blend(false);
        return;
    }
    made_.clear();
    stretch_->feed(l, r, frames, made_);
    emit(made_);
}

void Engine::finish(float ringSeconds) {
    const NoTinyNumbers guard;
    if (old_) {                                  // it ends in the middle of a change
        old_->finish(last_);
        stretch_->finish(fresh_);
        blend(true);
    } else {
        made_.clear();
        stretch_->finish(made_);
        emit(made_);
    }
    position_ = static_cast<double>(fed_);
    const double at = position_;
    made_.clear();
    made_.silence(effects_->delay());            // what the limiter still holds
    emit(made_);
    if (effects_->rings()) {
        constexpr int part = 1024;
        for (int left = static_cast<int>(ringSeconds * static_cast<float>(sampleRate_)); left > 0; left -= part) {
            made_.clear();
            made_.silence(part);
            const size_t from = out_.size();
            emit(made_);
            int most = 0;
            for (size_t i = from; i < out_.size(); i++) most = std::max(most, std::abs(static_cast<int>(out_[i])));
            if (static_cast<float>(most) < kQuiet * 32768) break;
        }
    }
    position_ = at;                              // the echo is after the song, not in it
}

// Everything after the stretching, and out.
void Engine::emit(Stereo &x) {
    int n = x.size();
    if (n == 0) return;
    float *l = x.ch[0].data(), *r = x.ch[1].data();
    position_ = std::min(position_ + n * static_cast<double>(params_.speed), static_cast<double>(fed_));
    effects_->run(l, r, n);
    if (drop_ > 0) {
        const int skip = std::min(drop_, n);
        drop_ -= skip, l += skip, r += skip, n -= skip;
    }
    const int slow = sampleRate_ / 200;          // 5 ms, so that a jump doesn't click
    for (int i = 0; i < n && rise_ < slow; i++, rise_++) {
        const float up = static_cast<float>(rise_) / static_cast<float>(slow);
        l[i] *= up, r[i] *= up;
    }
    const size_t from = out_.size();
    out_.resize(from + 2 * static_cast<size_t>(n));
    int16_t *to = out_.data() + from;
    const auto whole = [](float v) {
        return static_cast<int16_t>(std::lrintf(std::min(std::max(v * 32768.f, -32768.f), 32767.f)));
    };
    for (int i = 0; i < n; i++) to[2 * i] = whole(l[i]), to[2 * i + 1] = whole(r[i]);
}

int Engine::read(int16_t *out, int frames) {
    const int n = std::min(frames, available());
    std::copy_n(out_.data() + 2 * outRead_, 2 * static_cast<size_t>(n), out);
    outRead_ += n;
    if (outRead_ * 2 == out_.size()) out_.clear(), outRead_ = 0;
    return n;
}

}  // namespace sloreba
