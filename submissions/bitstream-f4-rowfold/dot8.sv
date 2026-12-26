// A radix-4 transducer feeding a signed column heap.
// A row stores the low magnitude flag in bit zero, not the raw Booth LSB.
// row[8] has negative weight. The other eight taps have positive weight.
module dot8(input wire [63:0] a, b, output wire signed [31:0] result);
  function automatic [8:0] taps(input [7:0] x, input l,m,h);
    reg unit, alt;
    reg [7:0] code;
    integer j;
    begin
      unit = l ^ m;
      alt = unit ? ~h : m;
      for (j = 0; j < 8; j = j + 1)
        code[j] = x[j] ? alt : h;
      taps[8] = code[7];
      taps[7:1] = unit ? code[7:1] : code[6:0];
      taps[0] = unit & x[0];
    end
  endfunction

  // Add the two implicit taps (q XOR h) and h to the incoming bit z.
  // If q is set their sum is one, otherwise it is twice h.
  function automatic [1:0] step(input q,h,z);
    step = {q ? z : h, q ^ z};
  endfunction

  // Same-sign and mixed-sign counters. For mix, x+y-z = 2*C-S.
  function automatic [1:0] trio(input x,y,z);
    trio = {(x ~^ y) ? y : z, (x ~^ y) ~^ z};
  endfunction
  function automatic [1:0] mix(input x,y,z);
    mix = {(x ^ z) ? x : y, (x ^ z) ^ y};
  endfunction

  wire [8:0] p00 = taps(a[7:0], 1'b0, b[0], b[1]);
  wire [8:0] p01 = taps(a[7:0], b[1], b[2], b[3]);
  wire [8:0] p02 = taps(a[7:0], b[3], b[4], b[5]);
  wire [8:0] p03 = taps(a[7:0], b[5], b[6], b[7]);
  wire [8:0] p10 = taps(a[15:8], 1'b0, b[8], b[9]);
  wire [8:0] p11 = taps(a[15:8], b[9], b[10], b[11]);
  wire [8:0] p12 = taps(a[15:8], b[11], b[12], b[13]);
  wire [8:0] p13 = taps(a[15:8], b[13], b[14], b[15]);
  wire [8:0] p20 = taps(a[23:16], 1'b0, b[16], b[17]);
  wire [8:0] p21 = taps(a[23:16], b[17], b[18], b[19]);
  wire [8:0] p22 = taps(a[23:16], b[19], b[20], b[21]);
  wire [8:0] p23 = taps(a[23:16], b[21], b[22], b[23]);
  wire [8:0] p30 = taps(a[31:24], 1'b0, b[24], b[25]);
  wire [8:0] p31 = taps(a[31:24], b[25], b[26], b[27]);
  wire [8:0] p32 = taps(a[31:24], b[27], b[28], b[29]);
  wire [8:0] p33 = taps(a[31:24], b[29], b[30], b[31]);
  wire [8:0] p40 = taps(a[39:32], 1'b0, b[32], b[33]);
  wire [8:0] p41 = taps(a[39:32], b[33], b[34], b[35]);
  wire [8:0] p42 = taps(a[39:32], b[35], b[36], b[37]);
  wire [8:0] p43 = taps(a[39:32], b[37], b[38], b[39]);
  wire [8:0] p50 = taps(a[47:40], 1'b0, b[40], b[41]);
  wire [8:0] p51 = taps(a[47:40], b[41], b[42], b[43]);
  wire [8:0] p52 = taps(a[47:40], b[43], b[44], b[45]);
  wire [8:0] p53 = taps(a[47:40], b[45], b[46], b[47]);
  wire [8:0] p60 = taps(a[55:48], 1'b0, b[48], b[49]);
  wire [8:0] p61 = taps(a[55:48], b[49], b[50], b[51]);
  wire [8:0] p62 = taps(a[55:48], b[51], b[52], b[53]);
  wire [8:0] p63 = taps(a[55:48], b[53], b[54], b[55]);
  wire [8:0] p70 = taps(a[63:56], 1'b0, b[56], b[57]);
  wire [8:0] p71 = taps(a[63:56], b[57], b[58], b[59]);
  wire [8:0] p72 = taps(a[63:56], b[59], b[60], b[61]);
  wire [8:0] p73 = taps(a[63:56], b[61], b[62], b[63]);
  wire [18:0] out;

  // Column 0
  wire [1:0] u0 = step(p10[0], b[9], p00[0]);
  wire [1:0] u1 = step(p20[0], b[17], u0[0]);
  wire [1:0] u2 = step(p30[0], b[25], u1[0]);
  wire [1:0] u3 = step(p40[0], b[33], u2[0]);
  wire [1:0] u4 = step(p50[0], b[41], u3[0]);
  wire [1:0] u5 = step(p60[0], b[49], u4[0]);
  wire [1:0] u6 = step(p70[0], b[57], u5[0]);
  assign out[0] = u6[0];

  // Column 1
  wire [1:0] u7 = trio(p00[1], (b[1] & ~p00[0]), p10[1]);
  wire [1:0] u8 = trio(p20[1], p30[1], p40[1]);
  wire [1:0] u9 = trio(p50[1], p60[1], p70[1]);
  wire [1:0] u10 = trio(u0[1], u1[1], u2[1]);
  wire [1:0] u11 = trio(u3[1], u4[1], u5[1]);
  wire [1:0] u12 = trio(u6[1], u7[0], u8[0]);
  wire [1:0] u13 = trio(u9[0], u10[0], u11[0]);
  wire h1 = u12[0] & u13[0];
  assign out[1] = u12[0] ^ u13[0];

  // Column 2
  wire [1:0] u14 = step(p01[0], b[3], p00[2]);
  wire [1:0] u15 = step(p11[0], b[11], p10[2]);
  wire [1:0] u16 = step(p21[0], b[19], p20[2]);
  wire [1:0] u17 = step(p31[0], b[27], p30[2]);
  wire [1:0] u18 = step(p41[0], b[35], p40[2]);
  wire [1:0] u19 = step(p51[0], b[43], p50[2]);
  wire [1:0] u20 = step(p61[0], b[51], p60[2]);
  wire [1:0] u21 = step(p71[0], b[59], p70[2]);
  wire [1:0] u22 = trio(u7[1], u8[1], u9[1]);
  wire [1:0] u23 = trio(u10[1], u11[1], u12[1]);
  wire [1:0] u24 = trio(u13[1], h1, u14[0]);
  wire [1:0] u25 = trio(u15[0], u16[0], u17[0]);
  wire [1:0] u26 = trio(u18[0], u19[0], u20[0]);
  wire [1:0] u27 = trio(u21[0], u22[0], u23[0]);
  wire [1:0] u28 = trio(u24[0], u25[0], u26[0]);
  wire h2 = u27[0] & u28[0];
  assign out[2] = u27[0] ^ u28[0];

  // Column 3
  wire [1:0] u29 = trio(p00[3], p01[1], p10[3]);
  wire [1:0] u30 = trio(p11[1], p20[3], p21[1]);
  wire [1:0] u31 = trio(p30[3], p31[1], p40[3]);
  wire [1:0] u32 = trio(p41[1], p50[3], p51[1]);
  wire [1:0] u33 = trio(p60[3], p61[1], p70[3]);
  wire [1:0] u34 = trio(p71[1], u14[1], u15[1]);
  wire [1:0] u35 = trio(u16[1], u17[1], u18[1]);
  wire [1:0] u36 = trio(u19[1], u20[1], u21[1]);
  wire [1:0] u37 = trio(u22[1], u23[1], u24[1]);
  wire [1:0] u38 = trio(u25[1], u26[1], u27[1]);
  wire [1:0] u39 = trio(u28[1], h2, u29[0]);
  wire [1:0] u40 = trio(u30[0], u31[0], u32[0]);
  wire [1:0] u41 = trio(u33[0], u34[0], u35[0]);
  wire [1:0] u42 = trio(u36[0], u37[0], u38[0]);
  wire [1:0] u43 = trio(u39[0], u40[0], u41[0]);
  wire h3 = u42[0] & u43[0];
  assign out[3] = u42[0] ^ u43[0];

  // Column 4
  wire [1:0] u44 = step(p02[0], b[5], p00[4]);
  wire [1:0] u45 = step(p12[0], b[13], p01[2]);
  wire [1:0] u46 = step(p22[0], b[21], p10[4]);
  wire [1:0] u47 = step(p32[0], b[29], p11[2]);
  wire [1:0] u48 = step(p42[0], b[37], p20[4]);
  wire [1:0] u49 = step(p52[0], b[45], p21[2]);
  wire [1:0] u50 = step(p62[0], b[53], p30[4]);
  wire [1:0] u51 = step(p72[0], b[61], p31[2]);
  wire [1:0] u52 = trio(p40[4], p41[2], p50[4]);
  wire [1:0] u53 = trio(p51[2], p60[4], p61[2]);
  wire [1:0] u54 = trio(p70[4], p71[2], u29[1]);
  wire [1:0] u55 = trio(u30[1], u31[1], u32[1]);
  wire [1:0] u56 = trio(u33[1], u34[1], u35[1]);
  wire [1:0] u57 = trio(u36[1], u37[1], u38[1]);
  wire [1:0] u58 = trio(u39[1], u40[1], u41[1]);
  wire [1:0] u59 = trio(u42[1], u43[1], h3);
  wire [1:0] u60 = trio(u44[0], u45[0], u46[0]);
  wire [1:0] u61 = trio(u47[0], u48[0], u49[0]);
  wire [1:0] u62 = trio(u50[0], u51[0], u52[0]);
  wire [1:0] u63 = trio(u53[0], u54[0], u55[0]);
  wire [1:0] u64 = trio(u56[0], u57[0], u58[0]);
  wire [1:0] u65 = trio(u59[0], u60[0], u61[0]);
  wire [1:0] u66 = trio(u62[0], u63[0], u64[0]);
  wire h4 = u65[0] & u66[0];
  assign out[4] = u65[0] ^ u66[0];

  // Column 5
  wire [1:0] u67 = trio(p00[5], p01[3], p02[1]);
  wire [1:0] u68 = trio(p10[5], p11[3], p12[1]);
  wire [1:0] u69 = trio(p20[5], p21[3], p22[1]);
  wire [1:0] u70 = trio(p30[5], p31[3], p32[1]);
  wire [1:0] u71 = trio(p40[5], p41[3], p42[1]);
  wire [1:0] u72 = trio(p50[5], p51[3], p52[1]);
  wire [1:0] u73 = trio(p60[5], p61[3], p62[1]);
  wire [1:0] u74 = trio(p70[5], p71[3], p72[1]);
  wire [1:0] u75 = trio(u44[1], u45[1], u46[1]);
  wire [1:0] u76 = trio(u47[1], u48[1], u49[1]);
  wire [1:0] u77 = trio(u50[1], u51[1], u52[1]);
  wire [1:0] u78 = trio(u53[1], u54[1], u55[1]);
  wire [1:0] u79 = trio(u56[1], u57[1], u58[1]);
  wire [1:0] u80 = trio(u59[1], u60[1], u61[1]);
  wire [1:0] u81 = trio(u62[1], u63[1], u64[1]);
  wire [1:0] u82 = trio(u65[1], u66[1], h4);
  wire [1:0] u83 = trio(u67[0], u68[0], u69[0]);
  wire [1:0] u84 = trio(u70[0], u71[0], u72[0]);
  wire [1:0] u85 = trio(u73[0], u74[0], u75[0]);
  wire [1:0] u86 = trio(u76[0], u77[0], u78[0]);
  wire [1:0] u87 = trio(u79[0], u80[0], u81[0]);
  wire [1:0] u88 = trio(u82[0], u83[0], u84[0]);
  wire [1:0] u89 = trio(u85[0], u86[0], u87[0]);
  wire h5 = u88[0] & u89[0];
  assign out[5] = u88[0] ^ u89[0];

  // Column 6
  wire [1:0] u90 = step(p03[0], b[7], p00[6]);
  wire [1:0] u91 = step(p13[0], b[15], p01[4]);
  wire [1:0] u92 = step(p23[0], b[23], p02[2]);
  wire [1:0] u93 = step(p33[0], b[31], p10[6]);
  wire [1:0] u94 = step(p43[0], b[39], p11[4]);
  wire [1:0] u95 = step(p53[0], b[47], p12[2]);
  wire [1:0] u96 = step(p63[0], b[55], p20[6]);
  wire [1:0] u97 = step(p73[0], b[63], p21[4]);
  wire [1:0] u98 = trio(p22[2], p30[6], p31[4]);
  wire [1:0] u99 = trio(p32[2], p40[6], p41[4]);
  wire [1:0] u100 = trio(p42[2], p50[6], p51[4]);
  wire [1:0] u101 = trio(p52[2], p60[6], p61[4]);
  wire [1:0] u102 = trio(p62[2], p70[6], p71[4]);
  wire [1:0] u103 = trio(p72[2], u67[1], u68[1]);
  wire [1:0] u104 = trio(u69[1], u70[1], u71[1]);
  wire [1:0] u105 = trio(u72[1], u73[1], u74[1]);
  wire [1:0] u106 = trio(u75[1], u76[1], u77[1]);
  wire [1:0] u107 = trio(u78[1], u79[1], u80[1]);
  wire [1:0] u108 = trio(u81[1], u82[1], u83[1]);
  wire [1:0] u109 = trio(u84[1], u85[1], u86[1]);
  wire [1:0] u110 = trio(u87[1], u88[1], u89[1]);
  wire [1:0] u111 = trio(h5, u90[0], u91[0]);
  wire [1:0] u112 = trio(u92[0], u93[0], u94[0]);
  wire [1:0] u113 = trio(u95[0], u96[0], u97[0]);
  wire [1:0] u114 = trio(u98[0], u99[0], u100[0]);
  wire [1:0] u115 = trio(u101[0], u102[0], u103[0]);
  wire [1:0] u116 = trio(u104[0], u105[0], u106[0]);
  wire [1:0] u117 = trio(u107[0], u108[0], u109[0]);
  wire [1:0] u118 = trio(u110[0], u111[0], u112[0]);
  wire [1:0] u119 = trio(u113[0], u114[0], u115[0]);
  wire [1:0] u120 = trio(u116[0], u117[0], u118[0]);
  wire h6 = u119[0] & u120[0];
  assign out[6] = u119[0] ^ u120[0];

  // Column 7
  wire [1:0] u121 = trio(p00[7], p01[5], p02[3]);
  wire [1:0] u122 = trio(p03[1], p10[7], p11[5]);
  wire [1:0] u123 = trio(p12[3], p13[1], p20[7]);
  wire [1:0] u124 = trio(p21[5], p22[3], p23[1]);
  wire [1:0] u125 = trio(p30[7], p31[5], p32[3]);
  wire [1:0] u126 = trio(p33[1], p40[7], p41[5]);
  wire [1:0] u127 = trio(p42[3], p43[1], p50[7]);
  wire [1:0] u128 = trio(p51[5], p52[3], p53[1]);
  wire [1:0] u129 = trio(p60[7], p61[5], p62[3]);
  wire [1:0] u130 = trio(p63[1], p70[7], p71[5]);
  wire [1:0] u131 = trio(p72[3], p73[1], u90[1]);
  wire [1:0] u132 = trio(u91[1], u92[1], u93[1]);
  wire [1:0] u133 = trio(u94[1], u95[1], u96[1]);
  wire [1:0] u134 = trio(u97[1], u98[1], u99[1]);
  wire [1:0] u135 = trio(u100[1], u101[1], u102[1]);
  wire [1:0] u136 = trio(u103[1], u104[1], u105[1]);
  wire [1:0] u137 = trio(u106[1], u107[1], u108[1]);
  wire [1:0] u138 = trio(u109[1], u110[1], u111[1]);
  wire [1:0] u139 = trio(u112[1], u113[1], u114[1]);
  wire [1:0] u140 = trio(u115[1], u116[1], u117[1]);
  wire [1:0] u141 = trio(u118[1], u119[1], u120[1]);
  wire [1:0] u142 = trio(h6, u121[0], u122[0]);
  wire [1:0] u143 = trio(u123[0], u124[0], u125[0]);
  wire [1:0] u144 = trio(u126[0], u127[0], u128[0]);
  wire [1:0] u145 = trio(u129[0], u130[0], u131[0]);
  wire [1:0] u146 = trio(u132[0], u133[0], u134[0]);
  wire [1:0] u147 = trio(u135[0], u136[0], u137[0]);
  wire [1:0] u148 = trio(u138[0], u139[0], u140[0]);
  wire [1:0] u149 = trio(u141[0], u142[0], u143[0]);
  wire [1:0] u150 = trio(u144[0], u145[0], u146[0]);
  wire [1:0] u151 = trio(u147[0], u148[0], u149[0]);
  wire h7 = u150[0] & u151[0];
  assign out[7] = u150[0] ^ u151[0];

  // Column 8
  wire [1:0] u152 = mix(p01[6], p02[4], p00[8]);
  wire [1:0] u153 = mix(p03[2], p11[6], p10[8]);
  wire [1:0] u154 = mix(p12[4], p13[2], p20[8]);
  wire [1:0] u155 = trio(p21[6], p22[4], p23[2]);
  wire [1:0] u156 = mix(p31[6], p32[4], p30[8]);
  wire [1:0] u157 = mix(p33[2], p41[6], p40[8]);
  wire [1:0] u158 = mix(p42[4], p43[2], p50[8]);
  wire [1:0] u159 = trio(p51[6], p52[4], p53[2]);
  wire [1:0] u160 = mix(p61[6], p62[4], p60[8]);
  wire [1:0] u161 = mix(p63[2], p71[6], p70[8]);
  wire [1:0] u162 = trio(p72[4], p73[2], u121[1]);
  wire [1:0] u163 = trio(u122[1], u123[1], u124[1]);
  wire [1:0] u164 = trio(u125[1], u126[1], u127[1]);
  wire [1:0] u165 = trio(u128[1], u129[1], u130[1]);
  wire [1:0] u166 = trio(u131[1], u132[1], u133[1]);
  wire [1:0] u167 = trio(u134[1], u135[1], u136[1]);
  wire [1:0] u168 = trio(u137[1], u138[1], u139[1]);
  wire [1:0] u169 = trio(u140[1], u141[1], u142[1]);
  wire [1:0] u170 = trio(u143[1], u144[1], u145[1]);
  wire [1:0] u171 = trio(u146[1], u147[1], u148[1]);
  wire [1:0] u172 = trio(u149[1], u150[1], u151[1]);
  wire [1:0] u173 = mix(u152[0], u153[0], h7);
  wire [1:0] u174 = mix(u154[0], u156[0], u155[0]);
  wire [1:0] u175 = mix(u157[0], u158[0], u159[0]);
  wire [1:0] u176 = mix(u160[0], u161[0], u162[0]);
  wire [1:0] u177 = trio(u163[0], u164[0], u165[0]);
  wire [1:0] u178 = trio(u166[0], u167[0], u168[0]);
  wire [1:0] u179 = trio(u169[0], u170[0], u171[0]);
  wire [1:0] u180 = trio(u172[0], u173[0], u174[0]);
  wire [1:0] u181 = trio(u175[0], u176[0], u177[0]);
  wire [1:0] u182 = trio(u178[0], u179[0], u180[0]);
  wire h8 = u181[0] & u182[0];
  assign out[8] = u181[0] ^ u182[0];

  // Column 9
  wire [1:0] u183 = trio(p01[7], p02[5], p03[3]);
  wire [1:0] u184 = trio(p11[7], p12[5], p13[3]);
  wire [1:0] u185 = trio(p21[7], p22[5], p23[3]);
  wire [1:0] u186 = trio(p31[7], p32[5], p33[3]);
  wire [1:0] u187 = trio(p41[7], p42[5], p43[3]);
  wire [1:0] u188 = trio(p51[7], p52[5], p53[3]);
  wire [1:0] u189 = trio(p61[7], p62[5], p63[3]);
  wire [1:0] u190 = trio(p71[7], p72[5], p73[3]);
  wire [1:0] u191 = trio(u152[1], u153[1], u154[1]);
  wire [1:0] u192 = trio(u155[1], u156[1], u157[1]);
  wire [1:0] u193 = trio(u158[1], u159[1], u160[1]);
  wire [1:0] u194 = trio(u161[1], u162[1], u163[1]);
  wire [1:0] u195 = trio(u164[1], u165[1], u166[1]);
  wire [1:0] u196 = trio(u167[1], u168[1], u169[1]);
  wire [1:0] u197 = trio(u170[1], u171[1], u172[1]);
  wire [1:0] u198 = trio(u173[1], u174[1], u175[1]);
  wire [1:0] u199 = mix(u177[1], u178[1], u176[1]);
  wire [1:0] u200 = trio(u179[1], u180[1], u181[1]);
  wire [1:0] u201 = trio(u182[1], h8, u183[0]);
  wire [1:0] u202 = trio(u184[0], u185[0], u186[0]);
  wire [1:0] u203 = trio(u187[0], u188[0], u189[0]);
  wire [1:0] u204 = trio(u190[0], u191[0], u192[0]);
  wire [1:0] u205 = trio(u193[0], u194[0], u195[0]);
  wire [1:0] u206 = mix(u196[0], u197[0], u198[0]);
  wire [1:0] u207 = mix(u200[0], u201[0], u199[0]);
  wire [1:0] u208 = trio(u202[0], u203[0], u204[0]);
  wire [1:0] u209 = mix(u206[0], u207[0], u205[0]);
  wire h9 = u208[0] & u209[0];
  assign out[9] = u208[0] ^ u209[0];

  // Column 10
  wire [1:0] u210 = mix(p02[6], p03[4], p01[8]);
  wire [1:0] u211 = mix(p12[6], p13[4], p11[8]);
  wire [1:0] u212 = mix(p22[6], p23[4], p21[8]);
  wire [1:0] u213 = mix(p32[6], p33[4], p31[8]);
  wire [1:0] u214 = mix(p42[6], p43[4], p41[8]);
  wire [1:0] u215 = mix(p52[6], p53[4], p51[8]);
  wire [1:0] u216 = mix(p62[6], p63[4], p61[8]);
  wire [1:0] u217 = mix(p72[6], p73[4], p71[8]);
  wire [1:0] u218 = trio(u183[1], u184[1], u185[1]);
  wire [1:0] u219 = trio(u186[1], u187[1], u188[1]);
  wire [1:0] u220 = trio(u189[1], u190[1], u191[1]);
  wire [1:0] u221 = trio(u192[1], u193[1], u194[1]);
  wire [1:0] u222 = trio(u195[1], u196[1], u197[1]);
  wire [1:0] u223 = mix(u199[1], u200[1], u198[1]);
  wire [1:0] u224 = trio(u201[1], u202[1], u203[1]);
  wire [1:0] u225 = trio(u204[1], u205[1], u206[1]);
  wire [1:0] u226 = mix(u207[1], u208[1], u209[1]);
  wire [1:0] u227 = mix(u210[0], u211[0], h9);
  wire [1:0] u228 = trio(u212[0], u213[0], u214[0]);
  wire [1:0] u229 = trio(u215[0], u216[0], u217[0]);
  wire [1:0] u230 = trio(u218[0], u219[0], u220[0]);
  wire [1:0] u231 = mix(u221[0], u222[0], u223[0]);
  wire [1:0] u232 = mix(u224[0], u225[0], u226[0]);
  wire [1:0] u233 = mix(u228[0], u229[0], u227[0]);
  wire [1:0] u234 = mix(u231[0], u232[0], u230[0]);
  wire h10 = u233[0] & u234[0];
  assign out[10] = u233[0] ^ u234[0];

  // Column 11
  wire [1:0] u235 = trio(p02[7], p03[5], p12[7]);
  wire [1:0] u236 = trio(p13[5], p22[7], p23[5]);
  wire [1:0] u237 = trio(p32[7], p33[5], p42[7]);
  wire [1:0] u238 = trio(p43[5], p52[7], p53[5]);
  wire [1:0] u239 = trio(p62[7], p63[5], p72[7]);
  wire [1:0] u240 = trio(p73[5], u210[1], u211[1]);
  wire [1:0] u241 = trio(u212[1], u213[1], u214[1]);
  wire [1:0] u242 = trio(u215[1], u216[1], u217[1]);
  wire [1:0] u243 = trio(u218[1], u219[1], u220[1]);
  wire [1:0] u244 = trio(u221[1], u222[1], u223[1]);
  wire [1:0] u245 = trio(u224[1], u225[1], u226[1]);
  wire [1:0] u246 = trio(u227[1], u228[1], u229[1]);
  wire [1:0] u247 = trio(u230[1], u231[1], u232[1]);
  wire [1:0] u248 = mix(u233[1], u234[1], h10);
  wire [1:0] u249 = trio(u235[0], u236[0], u237[0]);
  wire [1:0] u250 = trio(u238[0], u239[0], u240[0]);
  wire [1:0] u251 = trio(u241[0], u242[0], u243[0]);
  wire [1:0] u252 = mix(u244[0], u245[0], u246[0]);
  wire [1:0] u253 = trio(u247[0], u248[0], u249[0]);
  wire [1:0] u254 = mix(u250[0], u251[0], u252[0]);
  wire h11 = ~u253[0] & u254[0];
  assign out[11] = u253[0] ^ u254[0];

  // Column 12
  wire [1:0] u255 = mix(p02[8], p12[8], p03[6]);
  wire [1:0] u256 = mix(p13[6], p23[6], p22[8]);
  wire [1:0] u257 = mix(p32[8], p42[8], p33[6]);
  wire [1:0] u258 = mix(p43[6], p53[6], p52[8]);
  wire [1:0] u259 = mix(p62[8], p72[8], p63[6]);
  wire [1:0] u260 = trio(p73[6], u235[1], u236[1]);
  wire [1:0] u261 = trio(u237[1], u238[1], u239[1]);
  wire [1:0] u262 = trio(u240[1], u241[1], u242[1]);
  wire [1:0] u263 = trio(u243[1], u244[1], u245[1]);
  wire [1:0] u264 = mix(u246[1], u248[1], u247[1]);
  wire [1:0] u265 = trio(u249[1], u250[1], u251[1]);
  wire [1:0] u266 = trio(u252[1], u253[1], u254[1]);
  wire [1:0] u267 = mix(h11, u256[0], u255[0]);
  wire [1:0] u268 = mix(u257[0], u259[0], u258[0]);
  wire [1:0] u269 = trio(u260[0], u261[0], u262[0]);
  wire [1:0] u270 = trio(u263[0], u264[0], u265[0]);
  wire [1:0] u271 = mix(u266[0], u267[0], u268[0]);
  wire [1:0] u272 = mix(u269[0], u270[0], u271[0]);
  assign out[12] = u272[0];

  // Column 13
  wire [1:0] u273 = trio(p03[7], p13[7], p23[7]);
  wire [1:0] u274 = trio(p33[7], p43[7], p53[7]);
  wire [1:0] u275 = mix(p63[7], p73[7], u255[1]);
  wire [1:0] u276 = mix(u256[1], u258[1], u257[1]);
  wire [1:0] u277 = mix(u260[1], u261[1], u259[1]);
  wire [1:0] u278 = mix(u262[1], u263[1], u264[1]);
  wire [1:0] u279 = mix(u265[1], u266[1], u267[1]);
  wire [1:0] u280 = trio(u268[1], u269[1], u270[1]);
  wire [1:0] u281 = mix(u271[1], u272[1], u272[0]);
  wire [1:0] u282 = mix(u273[0], u274[0], u275[0]);
  wire [1:0] u283 = trio(u276[0], u277[0], u278[0]);
  wire [1:0] u284 = mix(u279[0], u281[0], u280[0]);
  wire [1:0] u285 = mix(u282[0], u283[0], u284[0]);
  assign out[13] = u285[0];

  // Column 14
  wire [1:0] u286 = trio(p03[8], p13[8], p23[8]);
  wire [1:0] u287 = trio(p33[8], p43[8], p53[8]);
  wire [1:0] u288 = mix(p63[8], p73[8], u273[1]);
  wire [1:0] u289 = trio(u274[1], u275[1], u276[1]);
  wire [1:0] u290 = trio(u277[1], u278[1], u279[1]);
  wire [1:0] u291 = trio(u280[1], u281[1], u282[1]);
  wire [1:0] u292 = trio(u283[1], u284[1], u285[1]);
  wire [1:0] u293 = mix(u286[0], u287[0], u288[0]);
  wire [1:0] u294 = trio(u289[0], u290[0], u291[0]);
  wire [1:0] u295 = mix(u293[0], u294[0], u292[0]);
  assign out[14] = u295[0];

  // Column 15
  wire [1:0] u296 = trio(u286[1], u287[1], u288[1]);
  wire [1:0] u297 = trio(u289[1], u290[1], u291[1]);
  wire [1:0] u298 = mix(u292[1], u293[1], u294[1]);
  wire [1:0] u299 = mix(u295[0], u296[0], u295[1]);
  wire [1:0] u300 = trio(u297[0], u298[0], u299[0]);
  assign out[15] = u300[0];

  // Column 16
  wire [1:0] u301 = mix(u296[1], u298[1], u297[1]);
  wire [1:0] u302 = mix(u300[1], u301[0], u299[1]);
  assign out[16] = u302[0];

  // Column 17
  wire [1:0] u303 = mix(u301[1], u302[0], u302[1]);
  assign out[17] = u303[0];

  // Column 18
  assign out[18] = u303[1];
  assign result = {{13{out[18]}}, out};
endmodule
