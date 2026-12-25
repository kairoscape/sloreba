/*
    Vector versions of the parts of Rubber Band's R3 engine that take the most time, two doubles at once.
    Part of Sloreba for Android, not of Rubber Band. Licensed like Sloreba and Rubber Band, under the GPL.

    Nothing here trades exactness for speed:
    - medians, peaks and phases give the same bits as the code they replace;
    - atan2, sine and cosine stay within about one unit in the last place, like the system's own;
    - the Fourier transform works in double precision, like Rubber Band's own.
*/
#ifndef SLOREBA_FAST_H
#define SLOREBA_FAST_H

#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace RubberBand {
namespace Fast {

typedef double V __attribute__((vector_size(16)));
typedef int64_t I __attribute__((vector_size(16)));

static inline V all(double x) { return V{x, x}; }
static inline V load(const double *p) { V v; memcpy(&v, p, 16); return v; }
static inline void store(double *p, V v) { memcpy(p, &v, 16); }
static inline V flip(V v) { return __builtin_shufflevector(v, v, 1, 0); }
static inline V lower(V a, V b) { return a < b ? a : b; }
static inline V higher(V a, V b) { return a < b ? b : a; }
static inline V bits(I i) { return (V)i; }
static const int64_t kSign = INT64_MIN;

static inline double lower(double a, double b) { return a < b ? a : b; }
static inline double higher(double a, double b) { return a < b ? b : a; }

// ---- angles ----------------------------------------------------------------------------------------------------

static inline V angle(V y, V x) {
    const V ax = __builtin_elementwise_abs(x), ay = __builtin_elementwise_abs(y);
    const V most = higher(ax, ay), least = lower(ax, ay);
    const I steep = ay > ax, back = (I)x < 0, middle = least > most * .66;
    const V over = middle ? least - most : least;
    V under = middle ? least + most : most;
    under = under == 0. ? all(1.) : under;
    const V t = over / under, z = t * t;
    // Cephes, atan.c (Stephen L. Moshier)
    const V p = (((z * -8.750608600031904122785E-1 - 1.615753718733365076637E1) * z - 7.500855792314704667340E1) * z
                 - 1.228866684490136173410E2) * z - 6.485021904942025371773E1;
    const V q = ((((z + 2.485846490142306297962E1) * z + 1.650270098316988542046E2) * z + 4.328810604912902668951E2) * z
                 + 4.853903996359136964868E2) * z + 1.945506571482613964425E2;
    V r = t + t * (z * (p / q));
    // what to add, in two parts: one double is not exact enough for a quarter turn
    V a = middle ? all(M_PI_4) : all(0.), b = middle ? all(3.061616997868382943E-17) : all(0.);
    r = steep ? -r : r;
    a = steep ? M_PI_2 - a : a;
    b = steep ? 6.123233995736765886E-17 - b : b;
    r = back ? -r : r;
    a = back ? M_PI - a : a;
    b = back ? 1.2246467991473531772E-16 - b : b;
    r = a + (r + b);
    return bits((I)r | ((I)y & kSign));
}

static inline void polar(double *mag, double *phase, const double *re, const double *im, int n) {
    int i = 0;
    for (; i + 2 <= n; i += 2) {
        const V x = load(re + i), y = load(im + i);
        store(mag + i, __builtin_elementwise_sqrt(x * x + y * y));
        store(phase + i, angle(y, x));
    }
    if (i < n) {
        const V x = {re[i], 1.}, y = {im[i], 0.};
        mag[i] = __builtin_elementwise_sqrt(x * x + y * y)[0];
        phase[i] = angle(y, x)[0];
    }
}

// for angles up to some thousands of turns; here they are within one
static inline void sinCos(V x, V &s, V &c) {
    const V turns = __builtin_elementwise_floor(x * M_2_PI + .5);
    const I q = __builtin_convertvector(turns, I);
    V r = x - turns * 1.57079625129699707031E0;
    r = r - turns * 7.54978941586159635336E-8;
    r = r - turns * 5.39030285815811905290E-15;
    const V z = r * r;
    const V a = r + r * (z * (((((z * 1.58962301576546568060E-10 - 2.50507477628578072866E-8) * z
                + 2.75573136213857245213E-6) * z - 1.98412698295895385996E-4) * z
                + 8.33333333332211858878E-3) * z - 1.66666666666666307295E-1));
    const V half = z * .5, w = 1. - half;                    // 1 - z/2, and what rounding took from it
    const V b = w + (((1. - w) - half) + z * (z * (((((z * -1.13585365213876817300E-11 + 2.08757008419747316778E-9) * z
                - 2.75573141792967388112E-7) * z + 2.48015872888517045348E-5) * z
                - 1.38888888888730564116E-3) * z + 4.16666666666665929218E-2)));
    const I odd = (q & 1) != 0;
    const V sine = odd ? b : a, cosine = odd ? a : b;
    s = bits((I)sine ^ ((q & 2) << 62));
    c = bits((I)cosine ^ (((q + 1) & 2) << 62));
}

static inline void cartesian(double *re, double *im, const double *mag, const double *phase, int n) {
    int i = 0;
    V s, c;
    for (; i + 2 <= n; i += 2) {
        sinCos(load(phase + i), s, c);
        const V m = load(mag + i);
        store(re + i, c * m);
        store(im + i, s * m);
    }
    if (i < n) {
        sinCos(all(phase[i]), s, c);
        re[i] = c[0] * mag[i];
        im[i] = s[0] * mag[i];
    }
}

// an angle brought within half a turn: mathmisc.h's princarg, the same steps
static inline V within(V a) {
    const V x = a + M_PI, y = all(-2. * M_PI);
    return (x - y * __builtin_elementwise_floor(x / y)) + M_PI;
}

// ---- medians ---------------------------------------------------------------------------------------------------

template <typename T> static inline void order(T &a, T &b) {
    const T low = lower(a, b);
    b = higher(a, b);
    a = low;
}

// the middle one of nine
template <typename T> static inline T middle(T a, T b, T c, T d, T e, T f, T g, T h, T i) {
    order(b, c); order(e, f); order(h, i); order(a, b); order(d, e); order(g, h); order(b, c); order(e, f); order(h, i);
    d = higher(a, d); f = lower(f, i); order(e, h);
    g = higher(d, g); e = higher(b, e); c = lower(c, f); e = lower(e, h);
    order(e, c); e = higher(g, e);
    return lower(e, c);
}

// ---- the Fourier transform ------------------------------------------------------------------------------------

// Real, for sizes that are a power of two: a complex one of half the size (Stockham, four at a time) and a last step.
class Transform {
public:
    explicit Transform(int size) : n_(size), m_(size / 2), work_(4 * size_t(m_)), last_(2 * size_t(m_ / 2 + 2)) {
        const auto turn = [](double part, double &c, double &s) {
            c = double(cosl(2.L * 3.14159265358979323846264338327950288L * part));
            s = double(-sinl(2.L * 3.14159265358979323846264338327950288L * part));
        };
        for (int len = m_; len >= 4; len /= 4) {
            const int quarter = len / 4;
            const size_t at = steps_.size();
            steps_.resize(at + 6 * size_t(quarter));
            for (int p = 0; p < quarter; p++) {
                for (int k = 1; k <= 3; k++) {
                    double *t = &steps_[at + size_t(2 * (k - 1) * quarter + p)];
                    turn(double(p) * k / len, t[0], t[quarter]);
                }
            }
        }
        for (int k = 0; k <= m_ / 2; k++) turn(double(k) / n_, last_[size_t(k)], last_[size_t(m_ / 2 + 2 + k)]);
    }

    static bool fits(int size) { return size >= 32 && (size & (size - 1)) == 0; }

    void forward(const double *in, double *re, double *im) {
        double *a = work_.data(), *b = a + m_;
        for (int i = 0; i < m_; i += 2) {
            const V x = load(in + 2 * i), y = load(in + 2 * i + 2);
            store(a + i, __builtin_shufflevector(x, y, 0, 2));
            store(b + i, __builtin_shufflevector(x, y, 1, 3));
        }
        const double *zr, *zi;
        run(a, b, zr, zi);
        re[0] = zr[0] + zi[0], im[0] = 0;
        re[m_] = zr[0] - zi[0], im[m_] = 0;
        const double *wr = last_.data(), *wi = wr + m_ / 2 + 2;
        const auto step = [&](V ar, V ai, V br, V bi, V cr, V ci, V &xr, V &xi, V &yr, V &yi) {
            const V er = (ar + br) * .5, ei = (ai - bi) * .5, or_ = (ai + bi) * .5, oi = (br - ar) * .5;
            const V tr = or_ * cr - oi * ci, ti = or_ * ci + oi * cr;
            xr = er + tr, xi = ei + ti, yr = er - tr, yi = ti - ei;
        };
        V xr, xi, yr, yi;
        int k = 1;
        for (; k + 1 < m_ - k - 1; k += 2) {
            const int j = m_ - k - 1;
            step(load(zr + k), load(zi + k), flip(load(zr + j)), flip(load(zi + j)), load(wr + k), load(wi + k), xr, xi, yr, yi);
            store(re + k, xr), store(im + k, xi), store(re + j, flip(yr)), store(im + j, flip(yi));
        }
        for (; k <= m_ - k; k++) {
            const int j = m_ - k;
            step(all(zr[k]), all(zi[k]), all(zr[j]), all(zi[j]), all(wr[k]), all(wi[k]), xr, xi, yr, yi);
            re[k] = xr[0], im[k] = xi[0], re[j] = yr[0], im[j] = yi[0];
        }
    }

    // not divided by the size, as in Rubber Band's own
    void inverse(const double *re, const double *im, double *out) {
        double *a = work_.data(), *b = a + m_;
        a[0] = re[0] + re[m_], b[0] = re[0] - re[m_];
        const double *wr = last_.data(), *wi = wr + m_ / 2 + 2;
        const auto step = [&](V ar, V ai, V br, V bi, V cr, V ci, V &xr, V &xi, V &yr, V &yi) {
            const V sr = ar + br, si = ai - bi, dr = ar - br, di = ai + bi;
            const V tr = dr * ci - di * cr, ti = dr * cr + di * ci;
            xr = sr + tr, xi = si + ti, yr = sr - tr, yi = ti - si;
        };
        V xr, xi, yr, yi;
        int k = 1;
        for (; k + 1 < m_ - k - 1; k += 2) {
            const int j = m_ - k - 1;
            step(load(re + k), load(im + k), flip(load(re + j)), flip(load(im + j)), load(wr + k), load(wi + k), xr, xi, yr, yi);
            store(a + k, xr), store(b + k, xi), store(a + j, flip(yr)), store(b + j, flip(yi));
        }
        for (; k <= m_ - k; k++) {
            const int j = m_ - k;
            step(all(re[k]), all(im[k]), all(re[j]), all(im[j]), all(wr[k]), all(wi[k]), xr, xi, yr, yi);
            a[k] = xr[0], b[k] = xi[0], a[j] = yr[0], b[j] = yi[0];
        }
        const double *zr, *zi;
        run(b, a, zi, zr);                                   // backwards: the two parts change places
        for (int i = 0; i < m_; i += 2) {
            const V x = load(zr + i), y = load(zi + i);
            store(out + 2 * i, __builtin_shufflevector(x, y, 0, 2));
            store(out + 2 * i + 2, __builtin_shufflevector(x, y, 1, 3));
        }
    }

private:
    const int n_, m_;
    std::vector<double> work_, steps_, last_;

    struct Four { V ar, ai, br, bi, cr, ci, dr, di; };

    static inline void four(Four &x) {
        const V pr = x.ar + x.cr, pi = x.ai + x.ci, mr = x.ar - x.cr, mi = x.ai - x.ci;
        const V qr = x.br + x.dr, qi = x.bi + x.di, nr = x.bi - x.di, ni = x.dr - x.br;      // n: (b - d) times -i
        x.ar = pr + qr, x.ai = pi + qi, x.cr = pr - qr, x.ci = pi - qi;
        x.br = mr + nr, x.bi = mi + ni, x.dr = mr - nr, x.di = mi - ni;
    }

    static inline void times(V &r, V &i, V c, V s) {
        const V t = r * c - i * s;
        i = r * s + i * c;
        r = t;
    }

    // from a and b (in work_, either way round) to wherever the answer ends up
    void run(double *a, double *b, const double *&re, const double *&im) {
        double *c = work_.data() + 2 * m_, *d = c + m_;
        const double *w = steps_.data();
        int len = m_, side = 1;
        for (; len >= 4; len /= 4, side *= 4) {
            const int q = len / 4, far = q * side;
            if (side == 1) {
                for (int p = 0; p < q; p += 2) {
                    Four x = {load(a + p), load(b + p), load(a + p + q), load(b + p + q),
                              load(a + p + 2 * q), load(b + p + 2 * q), load(a + p + 3 * q), load(b + p + 3 * q)};
                    four(x);
                    times(x.br, x.bi, load(w + p), load(w + q + p));
                    times(x.cr, x.ci, load(w + 2 * q + p), load(w + 3 * q + p));
                    times(x.dr, x.di, load(w + 4 * q + p), load(w + 5 * q + p));
                    double *r = c + 4 * p, *i = d + 4 * p;
                    store(r, __builtin_shufflevector(x.ar, x.br, 0, 2)), store(r + 2, __builtin_shufflevector(x.cr, x.dr, 0, 2));
                    store(r + 4, __builtin_shufflevector(x.ar, x.br, 1, 3)), store(r + 6, __builtin_shufflevector(x.cr, x.dr, 1, 3));
                    store(i, __builtin_shufflevector(x.ai, x.bi, 0, 2)), store(i + 2, __builtin_shufflevector(x.ci, x.di, 0, 2));
                    store(i + 4, __builtin_shufflevector(x.ai, x.bi, 1, 3)), store(i + 6, __builtin_shufflevector(x.ci, x.di, 1, 3));
                }
            } else {
                for (int p = 0; p < q; p++) {
                    const V c1 = all(w[p]), s1 = all(w[q + p]), c2 = all(w[2 * q + p]), s2 = all(w[3 * q + p]),
                            c3 = all(w[4 * q + p]), s3 = all(w[5 * q + p]);
                    const double *r = a + p * side, *i = b + p * side;
                    double *u = c + 4 * p * side, *v = d + 4 * p * side;
                    for (int k = 0; k < side; k += 2) {
                        Four x = {load(r + k), load(i + k), load(r + k + far), load(i + k + far),
                                  load(r + k + 2 * far), load(i + k + 2 * far), load(r + k + 3 * far), load(i + k + 3 * far)};
                        four(x);
                        if (p) times(x.br, x.bi, c1, s1), times(x.cr, x.ci, c2, s2), times(x.dr, x.di, c3, s3);
                        store(u + k, x.ar), store(v + k, x.ai), store(u + k + side, x.br), store(v + k + side, x.bi);
                        store(u + k + 2 * side, x.cr), store(v + k + 2 * side, x.ci);
                        store(u + k + 3 * side, x.dr), store(v + k + 3 * side, x.di);
                    }
                }
            }
            w += 6 * q;
            double *t = a; a = c, c = t;
            t = b; b = d, d = t;
        }
        if (len == 2) {
            const int h = m_ / 2;
            for (int k = 0; k < h; k += 2) {
                const V pr = load(a + k), pi = load(b + k), qr = load(a + k + h), qi = load(b + k + h);
                store(c + k, pr + qr), store(d + k, pi + qi), store(c + k + h, pr - qr), store(d + k + h, pi - qi);
            }
            a = c, b = d;
        }
        re = a, im = b;
    }
};

}  // namespace Fast
}  // namespace RubberBand

#endif
