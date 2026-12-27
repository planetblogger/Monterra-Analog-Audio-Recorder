/* Monterra Analog Audio Recorder – noise reduction of compact cassettes, types B and C, as a GStreamer element
 * License: GPL-3.0-or-later
 *
 * A model of the published circuits, not made, checked or licensed by Dolby Laboratories.
 *   Structure: R. Dolby, US 4490691 and "A 20 dB Audio Noise Reduction System for Consumer Applications" (JAES 31, 1983);
 *   parts of the B type filter and the control circuit: Wireless World, May 1975.
 *   Control law: fitted to the encode characteristics in the data sheets of LM1112, HA12141 and CXA1560.
 *
 * One stage: out = main(x) + clip(GAIN * side(x)). side() is a high-pass whose corner a control voltage moves upwards as soon
 * as there is music in the treble. Encoding makes quiet treble louder; decoding solves the same equation for x, with the same
 * control voltage – so it takes back exactly what the encoder did, and tape hiss goes down with it.
 * C type: two such stages one after the other, two octaves lower, with a treble cut in front against tape saturation. */
#include <gst/gst.h>
#include <gst/audio/gstaudiofilter.h>
#include <math.h>
#include <string.h>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif

#define PACKAGE "monterra-analog-audio-recorder"
#define RATE 48000.0
#define MOST 2                                  /* channels */

/* ------------------------------------------------------------------ the model */
typedef struct {
  double corner, moving, share;                 /* fixed and moving corner in Hz; ratio of the two capacitors */
  double gain, limit;                           /* of the side path; limit = most it may add, 1 = Dolby level */
  double sense;                                 /* of the control circuit */
  double e0, e1, ea;                            /* its treble emphasis */
  gboolean full, soft;                          /* full-wave rectifier; treble shelf in the main path */
} Kind;

/* emphasis (1+s*106us)/(1+s*10.6us) and (1+s*500us)/(1+s*50us), shelf (1+s*50us)/(1+s*70us), notch 20 kHz, Q 1, 12 dB,
 * as digital filters for 48 kHz that follow the analogue ones up to 20 kHz within 0.2 dB */
#define EMPH_B 4.927210007097877, -4.043922046778168, -0.11671203968029142
#define EMPH_L 8.35653811782481, -8.0154116674125, -0.6588735495876915
static const double SHELF[3] = { 0.7550795191128501, -0.4972328703205162, -0.7421533512076661 };
static const double NOTCH[5] = { 0.5912138223276043, 0.6947782563745419, 0.2883043408162408, 0.4688692360777738, 0.10542718344061333 };

static const Kind B_TYPE = { 1480, 720, 4.7 / 32.6, 2.317, 0.259, 1.0, EMPH_B, FALSE, FALSE };
static const Kind C_HIGH = { 480, 480, 0.3367, 2.600, 0.366, 1.314, EMPH_B, TRUE, TRUE };      /* 3 dB more headroom than B */
static const Kind C_LOW = { 480, 480, 0.3367, 2.267, 0.092, 1.219, EMPH_L, TRUE, FALSE };      /* 12 dB below the first */

/* conductance of the control element against the control voltage */
#define LAW_FROM 0.04413
#define LAW_UNIT 0.014077
#define LAW_POWER 1.6384
#define LAW_MOST 3000.0
#define DIODE 0.25                              /* a rise by more than this is followed within 1 to 2 ms */

typedef struct {
  double g1, r1, g2, g47;                       /* both capacitors and resistors as conductances */
  double k1, k2, k3, peak;                      /* smoothing: first, slow, fast for sudden rises */
  double j1, j2, shelf, emph, v1, v2, g;        /* state */
  const Kind *kind;
} Stage;

static void stage_init(Stage *s, const Kind *k) {
  double c2 = k->share;
  memset(s, 0, sizeof *s);
  s->kind = k;
  s->g1 = 2 * RATE;
  s->r1 = 2 * G_PI * k->corner;
  s->g2 = 2 * RATE * c2;
  s->g47 = c2 * 2 * G_PI * k->moving;
  s->k1 = 1 - exp(-1 / (RATE * 0.27e-3));       /* 2.7 kohm, 100 nF */
  s->k2 = 1 - exp(-1 / (RATE * (k->full ? 0.0445 : 0.089)));     /* 270 kohm, 330 nF; half of that in type C */
  s->k3 = 1 - exp(-1 / (RATE * 0.7e-3));        /* past the diode */
  s->peak = k->full ? G_PI / 2 : G_PI;          /* the mean of a rectified sine wave becomes its peak */
}

/* side path for this sample: B = a*x + h */
static inline void stage_look(const Stage *s, double *a, double *h) {
  double y = s->g2 + s->g47, f = s->g * s->g47, t = s->g1 + s->r1, d = t * (1 + f / y) + f;
  *a = s->g1 / d;
  *h = (-s->j1 + t * -s->j2 / y) / d;
}

/* x is known: move all states on */
static inline void stage_move(Stage *s, double x, double b) {
  const Kind *k = s->kind;
  double f = s->g * s->g47, d = (f * b + s->j2) / (s->g2 + s->g47), c, r;       /* d = voltage over the second capacitor */
  s->j1 = 2 * s->g1 * (x - b - d) - s->j1;
  s->j2 = 2 * s->g2 * d - s->j2;
  if (k->soft)
    s->shelf = SHELF[1] * x - SHELF[2] * (SHELF[0] * x + s->shelf);
  b *= k->sense;
  c = k->e0 * b + s->emph;
  s->emph = k->e1 * b - k->ea * c;
  r = s->peak * (k->full ? fabs(c) : c > 0 ? c : 0);
  s->v1 += s->k1 * (r - s->v1);
  s->v2 += s->k2 * (s->v1 - s->v2);
  if (s->v1 - s->v2 > DIODE)
    s->v2 += s->k3 * (s->v1 - s->v2 - DIODE);
  s->g = s->v2 <= LAW_FROM ? 0 : MIN(LAW_MOST, pow((s->v2 - LAW_FROM) / LAW_UNIT, LAW_POWER));
}

static inline double stage_encode(Stage *s, double x) {
  const Kind *k = s->kind;
  double a, h, b, y = k->soft ? SHELF[0] * x + s->shelf : x;
  stage_look(s, &a, &h);
  b = a * x + h;
  stage_move(s, x, b);
  return y + CLAMP(k->gain * b, -k->limit, k->limit);
}

static inline double stage_decode(Stage *s, double y) {
  const Kind *k = s->kind;
  double a, h, x, b, m = k->soft ? SHELF[0] : 1;
  stage_look(s, &a, &h);
  if (k->soft)
    y -= s->shelf;
  x = (y - k->gain * h) / (m + k->gain * a);
  b = a * x + h;
  if (fabs(k->gain * b) > k->limit) {
    x = (y - (b > 0 ? k->limit : -k->limit)) / m;
    b = a * x + h;
  }
  stage_move(s, x, b);
  return x;
}

typedef struct { Stage one, two; double n1, n2; } Channel;

static void channel_init(Channel *c, int type) {
  c->n1 = c->n2 = 0;
  stage_init(&c->one, type == 2 ? &C_HIGH : &B_TYPE);
  stage_init(&c->two, &C_LOW);
}

static inline double channel_step(Channel *c, int type, gboolean encode, double x) {
  double y;
  if (type == 1)
    return encode ? stage_encode(&c->one, x) : stage_decode(&c->one, x);
  if (encode) {
    y = NOTCH[0] * x + c->n1;
    c->n1 = NOTCH[1] * x - NOTCH[3] * y + c->n2;
    c->n2 = NOTCH[2] * x - NOTCH[4] * y;
    return stage_encode(&c->two, stage_encode(&c->one, y));
  }
  y = stage_decode(&c->one, stage_decode(&c->two, x));
  x = (y - c->n1) / NOTCH[0];
  c->n1 = NOTCH[1] * x - NOTCH[3] * y + c->n2;
  c->n2 = NOTCH[2] * x - NOTCH[4] * y;
  return x;
}

/* ------------------------------------------------------------------ the element */
typedef struct {
  GstAudioFilter base;
  int type, now;                                /* wanted, in use */
  gboolean encode, coding;
  double level, fade;                           /* peak of a sine wave at Dolby level in dBFS */
  Channel ch[MOST];
} Noise;
typedef struct { GstAudioFilterClass parent; } NoiseClass;

GType noise_get_type(void);
G_DEFINE_TYPE(Noise, noise, GST_TYPE_AUDIO_FILTER)
enum { P_0, P_TYPE, P_ENCODE, P_LEVEL };

static void noise_set(GObject *o, guint id, const GValue *v, GParamSpec *p) {
  Noise *n = (Noise *) o;
  GST_OBJECT_LOCK(n);
  switch (id) {
    case P_TYPE: n->type = g_value_get_int(v); break;
    case P_ENCODE: n->encode = g_value_get_boolean(v); break;
    case P_LEVEL: n->level = g_value_get_double(v); break;
    default: G_OBJECT_WARN_INVALID_PROPERTY_ID(o, id, p);
  }
  GST_OBJECT_UNLOCK(n);
}

static void noise_get(GObject *o, guint id, GValue *v, GParamSpec *p) {
  Noise *n = (Noise *) o;
  switch (id) {
    case P_TYPE: g_value_set_int(v, n->type); break;
    case P_ENCODE: g_value_set_boolean(v, n->encode); break;
    case P_LEVEL: g_value_set_double(v, n->level); break;
    default: G_OBJECT_WARN_INVALID_PROPERTY_ID(o, id, p);
  }
}

static gboolean noise_start(GstBaseTransform *t) {
  Noise *n = (Noise *) t;
  n->now = 0;
  n->fade = 1;
  return TRUE;
}

static GstFlowReturn noise_run(GstBaseTransform *t, GstBuffer *buf) {
  Noise *n = (Noise *) t;
  GstMapInfo m;
  int type, channels = GST_AUDIO_FILTER_CHANNELS(n), c;
  gboolean encode, change;
  double up, down;
  gsize i, frames;
  float *s;
  GST_OBJECT_LOCK(n);
  type = n->type;
  encode = n->encode;
  up = pow(10, -n->level / 20);
  GST_OBJECT_UNLOCK(n);
  if (!type && !n->now && n->fade >= 1)
    return GST_FLOW_OK;
  if (!gst_buffer_map(buf, &m, GST_MAP_READWRITE))
    return GST_FLOW_ERROR;
#if defined(__SSE2__)
  unsigned int old = _mm_getcsr();
  _mm_setcsr(old | 0x8040);                     /* no denormal numbers */
#endif
  down = 1 / up;
  s = (float *) m.data;
  frames = m.size / sizeof(float) / channels;
  for (i = 0; i < frames; i++, s += channels) {
    change = type != n->now || (type && encode != n->coding);
    if (change && n->fade <= 0) {               /* silent for a moment: change over without a click */
      n->now = type;
      n->coding = encode;
      for (c = 0; c < MOST; c++)
        channel_init(&n->ch[c], type);
      change = FALSE;
    }
    if (change)
      n->fade = MAX(0, n->fade - 1 / (RATE * 0.008));
    else if (n->fade < 1)
      n->fade = MIN(1, n->fade + 1 / (RATE * 0.03));
    for (c = 0; c < channels; c++) {
      double x = s[c];
      if (!isfinite(x))
        x = 0;
      if (n->now)
        x = down * channel_step(&n->ch[c], n->now, n->coding, x * up);
      s[c] = x * n->fade;
    }
  }
#if defined(__SSE2__)
  _mm_setcsr(old);
#endif
  gst_buffer_unmap(buf, &m);
  return GST_FLOW_OK;
}

static void noise_class_init(NoiseClass *k) {
  GObjectClass *o = G_OBJECT_CLASS(k);
  GstBaseTransformClass *t = GST_BASE_TRANSFORM_CLASS(k);
  GstCaps *caps = gst_caps_from_string("audio/x-raw,format=" GST_AUDIO_NE(F32) ",rate=48000,channels=[1,2],layout=interleaved");
  const GParamFlags f = G_PARAM_READWRITE | G_PARAM_STATIC_STRINGS;
  o->set_property = noise_set;
  o->get_property = noise_get;
  g_object_class_install_property(o, P_TYPE, g_param_spec_int("type", "Type", "0 = off, 1 = B, 2 = C", 0, 2, 0, f));
  g_object_class_install_property(o, P_ENCODE, g_param_spec_boolean("encode", "Encode", "Encode instead of decode", FALSE, f));
  g_object_class_install_property(o, P_LEVEL, g_param_spec_double("level", "Level", "Dolby level in dBFS", -40, 0, -15, f));
  gst_element_class_set_static_metadata(GST_ELEMENT_CLASS(k), "Cassette noise reduction", "Filter/Effect/Audio",
      "Encodes and decodes the cassette noise reduction types B and C", "Monterra");
  gst_audio_filter_class_add_pad_templates(GST_AUDIO_FILTER_CLASS(k), caps);
  gst_caps_unref(caps);
  t->transform_ip = noise_run;
  t->start = noise_start;
}

static void noise_init(Noise *n) {
  n->level = -15;
  n->fade = 1;
  gst_base_transform_set_in_place(GST_BASE_TRANSFORM(n), TRUE);
}

static gboolean plugin_init(GstPlugin *p) {
  return gst_element_register(p, "monterranoise", GST_RANK_NONE, noise_get_type());
}

GST_PLUGIN_DEFINE(GST_VERSION_MAJOR, 20, monterranoise, "Cassette noise reduction", plugin_init, "1.0", "GPL", PACKAGE, "Monterra")
