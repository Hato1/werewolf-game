#version 330 core

uniform sampler2D albedo;
uniform sampler2D mask;
uniform sampler2D normals;


uniform bool ignore_mask;
uniform vec3 main_light_position;
uniform bool main_light_directional;
uniform vec2 screen_size;
uniform int main_light_sample_count;
uniform float main_light_pixel_per_sample;
uniform float main_light_intensity;
uniform float main_light_radius;
uniform bool main_light_ignore_distance;


//you get 6 point lights and you'll like it!
uniform vec4 point_light_position_radius[6];
uniform vec4 point_light_color_intensity[6];
uniform float point_light_flicker_intensity[6];

uniform vec3 ambient_light;

uniform float Time;

in vec2 uvs;
layout (location = 0) out vec4 f_color;

float remap(float value, float min1, float max1, float min2, float max2) {
  return min2 + (value - min1) * (max2 - min2) / (max1 - min1);
}

//simplex noise function i got from https://gist.github.com/patriciogonzalezvivo/670c22f3966e662d2f83
vec3 permute(vec3 x) { return mod(((x*34.0)+1.0)*x, 289.0); }

float snoise(vec2 v){
  const vec4 C = vec4(0.211324865405187, 0.366025403784439,
           -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy) );
  vec2 x0 = v -   i + dot(i, C.xx);
  vec2 i1;
  i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod(i, 289.0);
  vec3 p = permute( permute( i.y + vec3(0.0, i1.y, 1.0 ))
  + i.x + vec3(0.0, i1.x, 1.0 ));
  vec3 m = max(0.5 - vec3(dot(x0,x0), dot(x12.xy,x12.xy),
    dot(x12.zw,x12.zw)), 0.0);
  m = m*m ;
  m = m*m ;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * ( a0*a0 + h*h );
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}
//end public code used

float evaluate_flicker(float light_intensity, float flicker_amount, int index){
    float noise = snoise(vec2(Time, float(index) * 16.0));
    return mix(light_intensity, light_intensity * remap(noise, -1.0, 1.0, 0.0, 1.0), flicker_amount);
}

vec3 main_light()
{
  vec2 deltaTexCoord = (uvs - main_light_position.rg);
  if(main_light_directional)
    deltaTexCoord = main_light_position.rg;
  deltaTexCoord *= 1.0 / float(main_light_sample_count) * main_light_pixel_per_sample;
  vec3 c = vec3(0.0);

  float illuminationDecay = 1.0;
  float Decay = 0.99;
  float light_distance = distance(uvs, main_light_position.rg);

  float Weight = 1.0;
  if(!main_light_ignore_distance)
    Weight = clamp(1.0 - (light_distance / main_light_radius), 0.0, 1.0);
  vec2 texCoord = uvs;

  for (int i = 0; i < main_light_sample_count; i++)
  {
    texCoord -= deltaTexCoord;
    vec3 light_sample = texture(mask, texCoord).rgb;
    light_sample *= illuminationDecay * Weight;
    c += light_sample;
    illuminationDecay *= Decay;
  }
  return (c * main_light_intensity);
}

vec3 process_light(int index, vec2 uvs){
    if(point_light_position_radius[index].a <= 0.0)
        return vec3(0.0);

    vec3 light_pos = point_light_position_radius[index].rgb;
    float light_radius = point_light_position_radius[index].a;
    vec3 _light_color = point_light_color_intensity[index].rgb;
    float light_intensity = point_light_color_intensity[index].a;
    float flicker = point_light_flicker_intensity[index];


    float aspect = screen_size.y/ screen_size.x;

    vec2 corrected_uvs = vec2(uvs.x,uvs.y);
    corrected_uvs.x *= aspect;
    corrected_uvs.x -= (light_pos.x * (aspect - 1.0));

    vec4 normal_sample = texture(normals, uvs);
    vec3 sample_normals = vec3(
        remap(normal_sample.r, 0.0, 1.0, -1.0, 1.0),
        -remap(normal_sample.g, 0.0, 1.0, -1.0, 1.0),
        -remap(normal_sample.b, 0.0, 1.0, -1.0, 1.0)
    );


    vec3 world_position = vec3(
        corrected_uvs.x + ((sample_normals.r * normal_sample.a) * screen_size.x),
        corrected_uvs.y + ((sample_normals.g * normal_sample.a) * screen_size.y),
        normal_sample.a);

    float start_distance = distance(light_pos, world_position);
    vec3 sample_bonus = vec3(0.0);
    float weight = 1.0;
    vec3 sample_dir_to_light = normalize(light_pos - world_position);
    float normal_influence = clamp(dot(sample_normals, sample_dir_to_light), 0.0, 1.0);

    if(normal_sample == vec4(0.0)){
        normal_influence = 1.0;
        start_distance = distance(light_pos.xy, world_position.xy);
    }

    float dist_weight = clamp(1.0 - (start_distance / light_radius), 0.0, 1.0);
    return _light_color * ((dist_weight * normal_influence) * evaluate_flicker(light_intensity, flicker, index));
}

void main() {
    vec4 sample_base = texture(albedo,uvs);
    vec3 light_samples = vec3(0.0);
    float light_mask = 0.0;
    for(int i = 0; i < point_light_color_intensity.length(); i++){
        vec3 light = process_light(i, uvs);
        light_samples += light;
        light_mask += light.x + light.y + light.z;
    }
    vec3 sample_total = sample_base.rgb +
    main_light()+(light_samples);

    if(!main_light_ignore_distance){
      f_color = vec4(sample_total.r,sample_total.g,sample_total.b, 1.0);
    }
    else{
      f_color = vec4(sample_total.r , sample_total.g , sample_total.b , 1.0);
    }
}
