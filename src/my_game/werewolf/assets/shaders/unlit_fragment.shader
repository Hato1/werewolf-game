#version 330 core
//displays the image as is. no funny business
uniform sampler2D tex;
uniform sampler2D lit_layer;

in vec2 uvs;
 layout (location = 0)out vec4 f_color;

void main() {
    vec4 sample = texture(tex, uvs ).rgba;
    vec4 lit = texture(lit_layer, vec2(uvs.r, 1-uvs.g)).rgba;
    vec4 mix = vec4(mix(lit.r,sample.r,sample.a), mix(lit.g, sample.g , sample.a), mix(lit.b, sample.b , sample.a), sample.a);
    if(sample.a == 0)
        f_color = lit;
    else
        f_color = sample;
}
