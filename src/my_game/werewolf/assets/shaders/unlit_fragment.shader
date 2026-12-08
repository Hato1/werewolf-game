#version 330 core
//displays the image as is. no funny business
uniform sampler2D tex;
uniform sampler2D lit_layer;

in vec2 uvs;
layout (location = 0) out vec4 f_color;

void main() {
    vec4 texel = texture(tex, uvs).rgba;
    vec4 lit = texture(lit_layer, vec2(uvs.r, 1.0 - uvs.g)).rgba;
    vec4 mixed = vec4(
        mix(lit.r, texel.r, texel.a),
        mix(lit.g, texel.g, texel.a),
        mix(lit.b, texel.b, texel.a),
        texel.a
    );
    if(texel.a == 0.0)
        f_color = lit;
    else
        f_color = mixed;
}
