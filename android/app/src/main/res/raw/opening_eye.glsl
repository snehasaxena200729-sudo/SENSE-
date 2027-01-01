// SENSE's opening picture: an eye of liquid gold. Waves like sound run outward from the pupil.
// u is measured from the middle of the eye; the iris ends at 1.
precision highp float;
uniform float t;      // seconds
uniform vec2 c;       // middle of the eye, in pixels
uniform float s;      // radius of the iris, in pixels

float hash(vec3 p) { p = fract(p * .3183 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * (3. - 2. * f);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float pupil() { return .30 + .018 * sin(t * .9) + .008 * sin(t * 2.3); }

// How high the gold stands: muscle threads from the pupil to the edge, the inner ring, and the waves
float height(vec2 u) {
  float r = length(u), p = pupil(), x = clamp((r - p) / (1. - p), 0., 1.);
  vec2 k = u / max(r, .001);
  float bend = noise(vec3(k * 3., r * 3. + 7.));
  float thick = noise(vec3(k * 13. + bend * 1.6, r * 1.7 - t * .03));
  float thin = noise(vec3(k * 34. + bend * 2., r * 2.6 + 3.));
  float edge = .24 + .07 * noise(vec3(k * 6., 2.));
  float ring = exp(-pow((x - edge) * 13., 2.));
  float pits = smoothstep(.62, .80, noise(vec3(k * 6.5, r * 5.5 + 11.))) * smoothstep(.25, .4, x) * smoothstep(.95, .7, x);
  float wave = sin(r * 25. - t * 2.6) * exp(-x * .5);
  return (1. - abs(2. * thick - 1.)) * .060 + (1. - abs(2. * thin - 1.)) * .024 + ring * .030 - pits * .040
       + wave * .021 - smoothstep(.10, .0, x) * .05 - smoothstep(.82, 1., x) * .07;
}

vec3 gold(float y) {   // what polished gold reflects, from the dark floor up to the bright window
  vec3 col = mix(vec3(.13, .025, .010), vec3(.66, .21, .05), smoothstep(-.85, -.15, y));
  col = mix(col, vec3(1., .62, .17), smoothstep(-.18, .34, y));
  return mix(col, vec3(1., .94, .74), smoothstep(.48, 1.05, y));
}

void main() {
  vec2 u = (gl_FragCoord.xy - c) / s;
  float r = length(u), p = pupil(), px = 1.5 / s;
  vec3 col = vec3(0.);
  float a = 0.;
  if (r < 1.) {
    float x = clamp((r - p) / (1. - p), 0., 1.), e = .0045, h = height(u);
    vec2 g = vec2(height(u + vec2(e, 0.)) - h, height(u + vec2(0., e)) - h) / e;
    vec3 N = normalize(vec3(-g * .95 - u * .30, 1.));
    vec3 R = reflect(normalize(vec3(u * .35, -1.)), N), L = normalize(vec3(-.5, .7, .8));
    col = gold(R.y * .85 - R.x * .5 + .10);
    col *= mix(vec3(.62, .40, .24), vec3(1.14), smoothstep(.01, .085, h));   // the gaps between threads lie in shadow
    col += vec3(1., .90, .62) * pow(max(dot(R, L), 0.), 34.) * .75;
    col = mix(col, col * vec3(.50, .17, .06), smoothstep(.55, .98, x) * .92);   // darker, redder edge, as in a real eye
    col += vec3(1., .50, .12) * exp(-x * 7.) * .22;
    col *= 1. - .45 * smoothstep(.15, .95, u.y) * smoothstep(.55, 1., r);   // shadow of the upper lid
    col *= smoothstep(0., .05, x);                                          // soft edge of the pupil
    // the pupil is deep, with a faint warm room mirrored in it
    float in_p = 1. - smoothstep(p - .01, p + .012, r);
    vec3 deep = vec3(.012, .005, .004) + vec3(.42, .17, .05) * pow(r / p, 5.) * .30 * smoothstep(.3, -.3, u.y);
    col = mix(col, deep, in_p);
    // the clear cornea over everything: a window above, its glow below, a wet rim
    float z = sqrt(1. - r * r);
    vec2 w = (u - vec2(-.30, .36)) * mat2(.94, -.34, .34, .94);
    vec2 q = abs(w) - vec2(.125, .155);
    float win = 1. - smoothstep(-.012, .018, length(max(q, 0.)) + min(max(q.x, q.y), 0.) - .035);
    float bars = smoothstep(.006, .014, abs(w.x)) * smoothstep(.006, .014, abs(w.y + .02));
    col = mix(col, vec3(1., .97, .90), win * bars * (.60 + .32 * smoothstep(-.2, .2, w.y - w.x)));
    vec2 v = u - vec2(.36, -.44);
    col += vec3(1., .78, .46) * exp(-dot(v, v) * 26.) * .30;
    col += vec3(1., .86, .66) * smoothstep(.55, .0, length(u - vec2(-.30, .36))) * .10;
    col += vec3(1., .52, .18) * pow(1. - z, 2.6) * .50;
    a = 1. - smoothstep(1. - 2. * px, 1., r);
    col *= a;
  }
  // light around the eye, and one faint ring that travels out with the waves
  float o = max(r - 1., 0.), fade = smoothstep(1.13, 1., r);
  float glow = exp(-o * 13.) * .60 * (1. - a) * fade;
  gl_FragColor = vec4(min(col + vec3(1., .42, .10) * glow, 1.), max(a, glow * .5));
}
