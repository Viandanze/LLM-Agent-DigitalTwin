/**
 * arduino_ultrasonic_v3.ino — Signed ultrasonic telemetry for the
 * Week24 Day5 multi-source fusion demo.
 *
 * Hardware : Arduino UNO R3 + HC-SR04 (TRIG=3, ECHO=4, NewPing)
 * Output   : 115200 baud, one JSON line per sample (~5 Hz)
 *
 * Line format (all numbers INTEGERS — see fusion_engine.py decision #1:
 * AVR printf has no %f; floats are never signed):
 *   {"src":"arduino:hcsr04","seq":42,"ts_ms":123456,"dist_mm":834,
 *    "sig":"<hmac-sha256 hex of 'arduino:hcsr04|42|123456|834'>"}
 *
 * Secret   : compile-time. The dev default matches DT_COMMAND_SECRET so
 *            the whole demo runs out of the box; in production flash a
 *            per-device key (rotate together with the Pi side).
 *
 * Clock    : the UNO has no RTC — ts_ms is device uptime (millis()),
 *            only a consistency reference. The bridge stamps bridge_ts
 *            at receive time; replay is stopped by strict seq
 *            monotonicity (fusion_engine.SensorVerifier).
 *
 * RAM budget: ~224 B of stack for HMAC + PROGMEM K-table (256 B in
 *            flash). Fits the UNO's 2 KB with NewPing comfortably.
 */

#include <Arduino.h>
#include <avr/pgmspace.h>
#include <NewPing.h>
#include <string.h>

// ---------------------------------------------------------------------------
// Configuration
// ---------------------------------------------------------------------------

#define TRIG_PIN        3
#define ECHO_PIN        4
#define MAX_DISTANCE_CM 200

#define BAUD_RATE       115200
#define SAMPLE_MS       200     // 5 Hz telemetry
#define PING_GAP_MS     30      // echo blanking between pings
#define MEDIAN_N        3       // 3-ping median filter
#define NO_ECHO_MM      5000    // sentinel: no echo -> hide the obstacle

// must match DT_COMMAND_SECRET on the Pi (dev default shown)
static const char* SECRET = "dev-only-secret-change-me-0x5eed";
static const char* SRC_ID  = "arduino:hcsr04";

NewPing sonar(TRIG_PIN, ECHO_PIN, MAX_DISTANCE_CM);

unsigned long g_last_sample = 0;
uint32_t      g_seq = 0;

// ---------------------------------------------------------------------------
// SHA-256 (compact public-domain style implementation)
// ---------------------------------------------------------------------------

typedef struct {
    uint32_t state[8];
    uint64_t bitlen;
    uint8_t  data[64];
    uint32_t datalen;
} sha256_ctx;

static const uint32_t k256[64] PROGMEM = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b,
    0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7,
    0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152,
    0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
    0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819,
    0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f,
    0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
};

#define ROTR(x, n)  (((x) >> (n)) | ((x) << (32 - (n))))
#define CH(x, y, z)  (((x) & (y)) ^ (~(x) & (z)))
#define MAJ(x, y, z) (((x) & (y)) ^ ((x) & (z)) ^ ((y) & (z)))
#define EP0(x)  (ROTR(x, 2) ^ ROTR(x, 13) ^ ROTR(x, 22))
#define EP1(x)  (ROTR(x, 6) ^ ROTR(x, 11) ^ ROTR(x, 25))
#define SIG0(x) (ROTR(x, 7) ^ ROTR(x, 18) ^ ((x) >> 3))
#define SIG1(x) (ROTR(x, 17) ^ ROTR(x, 19) ^ ((x) >> 10))

static void sha256_transform(sha256_ctx *ctx, const uint8_t data[]) {
    uint32_t a, b, c, d, e, f, g, h, t1, t2, m[64];

    for (int i = 0; i < 16; i++)
        m[i] = ((uint32_t)data[i * 4] << 24) |
               ((uint32_t)data[i * 4 + 1] << 16) |
               ((uint32_t)data[i * 4 + 2] << 8) |
               ((uint32_t)data[i * 4 + 3]);
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = SIG0(m[i - 15]);
        uint32_t s1 = SIG1(m[i - 2]);
        m[i] = m[i - 16] + s0 + m[i - 7] + s1;
    }

    a = ctx->state[0]; b = ctx->state[1]; c = ctx->state[2];
    d = ctx->state[3]; e = ctx->state[4]; f = ctx->state[5];
    g = ctx->state[6]; h = ctx->state[7];

    for (int i = 0; i < 64; i++) {
        t1 = h + EP1(e) + CH(e, f, g) +
             pgm_read_dword_near(k256 + i) + m[i];
        t2 = EP0(a) + MAJ(a, b, c);
        h = g; g = f; f = e; e = d + t1;
        d = c; c = b; b = a; a = t1 + t2;
    }

    ctx->state[0] += a; ctx->state[1] += b; ctx->state[2] += c;
    ctx->state[3] += d; ctx->state[4] += e; ctx->state[5] += f;
    ctx->state[6] += g; ctx->state[7] += h;
}

static void sha256_init(sha256_ctx *ctx) {
    ctx->datalen = 0;
    ctx->bitlen = 0;
    ctx->state[0] = 0x6a09e667; ctx->state[1] = 0xbb67ae85;
    ctx->state[2] = 0x3c6ef372; ctx->state[3] = 0xa54ff53a;
    ctx->state[4] = 0x510e527f; ctx->state[5] = 0x9b05688c;
    ctx->state[6] = 0x1f83d9ab; ctx->state[7] = 0x5be0cd19;
}

static void sha256_update(sha256_ctx *ctx, const uint8_t *data,
                          size_t len) {
    for (size_t i = 0; i < len; i++) {
        ctx->data[ctx->datalen] = data[i];
        ctx->datalen++;
        if (ctx->datalen == 64) {
            sha256_transform(ctx, ctx->data);
            ctx->bitlen += 512;
            ctx->datalen = 0;
        }
    }
}

static void sha256_final(sha256_ctx *ctx, uint8_t hash[]) {
    size_t i = ctx->datalen;

    if (ctx->datalen < 56) {
        ctx->data[i++] = 0x80;
        while (i < 56) ctx->data[i++] = 0x00;
    } else {
        ctx->data[i++] = 0x80;
        while (i < 64) ctx->data[i++] = 0x00;
        sha256_transform(ctx, ctx->data);
        memset(ctx->data, 0, 56);
    }

    ctx->bitlen += ctx->datalen * 8;
    ctx->data[63] = (uint8_t)(ctx->bitlen);
    ctx->data[62] = (uint8_t)(ctx->bitlen >> 8);
    ctx->data[61] = (uint8_t)(ctx->bitlen >> 16);
    ctx->data[60] = (uint8_t)(ctx->bitlen >> 24);
    ctx->data[59] = (uint8_t)(ctx->bitlen >> 32);
    ctx->data[58] = (uint8_t)(ctx->bitlen >> 40);
    ctx->data[57] = (uint8_t)(ctx->bitlen >> 48);
    ctx->data[56] = (uint8_t)(ctx->bitlen >> 56);
    sha256_transform(ctx, ctx->data);

    for (int i2 = 0; i2 < 4; i2++) {
        for (int j = 0; j < 8; j++)
            hash[i2 + j * 4] =
                (uint8_t)((ctx->state[j] >> (24 - i2 * 8)) & 0xff);
    }
}

// ---------------------------------------------------------------------------
// HMAC-SHA256 (RFC 2104): H((K^opad) || H((K^ipad) || msg))
// ---------------------------------------------------------------------------

static void hmac_sha256(const char *key, size_t keylen,
                        const char *msg, size_t msglen,
                        uint8_t out[32]) {
    uint8_t k[64];
    memset(k, 0, sizeof(k));
    if (keylen > 64) {
        sha256_ctx c;
        sha256_init(&c);
        sha256_update(&c, (const uint8_t *)key, keylen);
        sha256_final(&c, k);            // keys > 64 B are hashed first
    } else {
        memcpy(k, key, keylen);
    }

    uint8_t ipad[64], opad[64], inner[32];
    for (int i = 0; i < 64; i++) {
        ipad[i] = k[i] ^ 0x36;
        opad[i] = k[i] ^ 0x5c;
    }

    sha256_ctx c;
    sha256_init(&c);
    sha256_update(&c, ipad, 64);
    sha256_update(&c, (const uint8_t *)msg, msglen);
    sha256_final(&c, inner);

    sha256_init(&c);
    sha256_update(&c, opad, 64);
    sha256_update(&c, inner, 32);
    sha256_final(&c, out);
}

// ---------------------------------------------------------------------------
// Distance reading: 3-ping median (single HC-SR04 echoes are noisy)
// ---------------------------------------------------------------------------

static int32_t read_distance_mm() {
    unsigned int d[MEDIAN_N];
    for (int i = 0; i < MEDIAN_N; i++) {
        d[i] = sonar.ping_cm();
        delay(PING_GAP_MS);
    }
    // insertion sort of 3 elements
    for (int i = 1; i < MEDIAN_N; i++) {
        unsigned int v = d[i];
        int j = i - 1;
        while (j >= 0 && d[j] > v) {
            d[j + 1] = d[j];
            j--;
        }
        d[j + 1] = v;
    }
    unsigned int cm = d[MEDIAN_N / 2];
    if (cm == 0) return NO_ECHO_MM;     // timeout -> hide sentinel
    return (int32_t)cm * 10;            // cm -> mm
}

// ---------------------------------------------------------------------------
// Setup / loop
// ---------------------------------------------------------------------------

void setup() {
    Serial.begin(BAUD_RATE);
    Serial.println("{\"boot\":\"arduino:hcsr04\",\"fw\":\"v3.0\","
                   "\"note\":\"signed ultrasonic telemetry, 5Hz\"}");
}

void loop() {
    unsigned long now = millis();
    if (now - g_last_sample < SAMPLE_MS) return;
    g_last_sample = now;

    int32_t mm = read_distance_mm();
    uint32_t ts_ms = (uint32_t)now;     // uptime; wraps after 49 days
    g_seq++;

    // canonical integer payload — must byte-match
    // fusion_engine.sensor_payload_str()
    char payload[64];
    snprintf(payload, sizeof(payload), "%s|%lu|%lu|%ld",
             SRC_ID, (unsigned long)g_seq, (unsigned long)ts_ms,
             (long)mm);

    uint8_t mac[32];
    hmac_sha256(SECRET, strlen(SECRET), payload, strlen(payload), mac);

    static const char hx[] = "0123456789abcdef";
    char hex[65];
    for (int i = 0; i < 32; i++) {
        hex[2 * i]     = hx[mac[i] >> 4];
        hex[2 * i + 1] = hx[mac[i] & 0x0f];
    }
    hex[64] = '\0';

    Serial.print("{\"src\":\"");   Serial.print(SRC_ID);
    Serial.print("\",\"seq\":");   Serial.print((unsigned long)g_seq);
    Serial.print(",\"ts_ms\":");   Serial.print((unsigned long)ts_ms);
    Serial.print(",\"dist_mm\":"); Serial.print((long)mm);
    Serial.print(",\"sig\":\"");   Serial.print(hex);
    Serial.println("\"}");
}
