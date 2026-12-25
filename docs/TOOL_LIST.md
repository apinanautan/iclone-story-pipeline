# รายการเครื่องมือ Studio Hub (สร้างอัตโนมัติ)

ใช้ `python -X utf8 scripts/tool_pick.py "งานที่จะทำ"` หรือ MCP `studio_tool_pick` เพื่อให้เลือกอันเดียว
ทั้งหมด 208 ตัว อัปเดตด้วย `--write-list`

## เรื่อง / สตอรี่บอร์ด (3)
1. Sapling Tree Gen — `build-sapling`
2. Storyboard Timing · Angelo — `angelo-board-timing`
3. storyboard_sketch_generate — `mcp:story:storyboard_sketch_generate`

## ฉาก / พร็อพ (13)
4. BDA · Blender Design Anchor — `bda-anchor`
5. BDA · ตรวจและแก้พร็อพ — `build-bda`
6. Bob 3D · สร้างโมเดล / พร็อป — `build-bob`
7. Forma · พร็อพทรงแข็ง — `build-forma`
8. Forma: hard-surface และพร็อพ — `forma-mesh`
9. Geometry Nodes · กระจายต้นไม้และของซ้ำ — `build-geometry-nodes`
10. Infinigen — `build-infinigen`
11. Merge Scene · รวมฉาก iClone — `mcp:story:merge-scene`
12. prop_3d — `source:tools/prop_3d.py`
13. scene_command — `mcp:story:scene_command`
14. studio_shortcuts — `mcp:story:studio_shortcuts`
15. studio_tool_pick — `mcp:story:studio_tool_pick`
16. ฟิต Mesh ตามร่าง — `fit`

## ตัวละคร / ชุด (CC5) (152)
17. AC9 — `ac9-cloth`
18. Actor Placement · วางและย้ายตัวละคร — `mcp:story:actor-placement`
19. Bake ผิวผ้าและรายละเอียดกระดุม — `fabric-bake`
20. Base Color แยกตามช่องวัสดุ — `uv-split`
21. Blender / CC5: ตรวจชุดรวมภาพเดียว — `garment-qa`
22. CC5 Studio: Face UV / Scalp — `face-uv-studio`
23. CC5 ↔ Blender — `datalink`
24. Normal / Bump · ตะเข็บ / กระเป๋า — `normal`
25. PartFit · ฟิตเฉพาะจุดชน (ต่อจาก AC9 ได้) — `ac9-partfit-contact`
26. Preview / ขั้นจริง — `cc5-preview`
27. RigFit · CPU Contact & Skin Weight — `rigfit-cpu`
28. TRELLIS.2 · รูปเดียวเป็นเมช (StableGen) — `stablegen-trellis2`
29. UV แยกชิ้นพร้อมชื่อ — `uv-layout`
30. ai_cc5 — `source:tools/ai_cc5.py`
31. ai_cc5_cloth3d — `source:tools/ai_cc5_cloth3d.py`
32. ai_cc5_continue — `source:tools/ai_cc5_continue.py`
33. ai_cc5_progress — `source:tools/ai_cc5_progress.py`
34. ai_cc5_state — `source:tools/ai_cc5_state.py`
35. ai_cc5_update — `source:tools/ai_cc5_update.py`
36. align_export — `source:tools/garment_pipeline/blender/align_export.py`
37. base_chars — `source:tools/base_chars.py`
38. build_gdrive_hair_catalog — `source:tools/build_gdrive_hair_catalog.py`
39. build_reallusion_custom_catalog — `source:tools/build_reallusion_custom_catalog.py`
40. build_story_catalog_10_per_sheet — `source:tools/build_story_catalog_10_per_sheet.py`
41. build_story_wardrobe_catalog — `source:tools/build_story_wardrobe_catalog.py`
42. build_wardrobe_db — `source:tools/build_wardrobe_db.py`
43. build_wardrobe_verified — `source:tools/build_wardrobe_verified.py`
44. catalog_classify — `source:tools/catalog_classify.py`
45. catalog_html — `source:tools/catalog_html.py`
46. catalog_prep — `source:tools/catalog_prep.py`
47. cc5_build_queue — `source:tools/cc5_build_queue.py`
48. cc5_culture_gate — `source:tools/cc5_culture_gate.py`
49. cc5_export_recovery — `source:tools/cc5_export_recovery.py`
50. cc5_garment_checklist_ui — `source:cc5_plugin/CC5Bridge/cc5_garment_checklist_ui.py`
51. cc5_garment_fit_solver — `source:cc5_plugin/CC5Bridge/cc5_garment_fit_solver.py`
52. cc5_garment_repair — `source:cc5_plugin/CC5Bridge/cc5_garment_repair.py`
53. cc5_production_flow — `source:tools/cc5_production_flow.py`
54. cc5_production_preflight — `source:tools/cc5_production_preflight.py`
55. cc5_sleeve_flow_router — `source:cc5_plugin/CC5Bridge/cc5_sleeve_flow_router.py`
56. cc5_sleeve_guide — `source:cc5_plugin/CC5Bridge/cc5_sleeve_guide.py`
57. cc5_studio_inventory — `source:tools/cc5_studio_inventory.py`
58. cc5_studio_mainline — `source:tools/cc5_studio_mainline.py`
59. cc5_studio_route — `source:tools/cc5_studio_route.py`
60. cc5_studio_workflow_page — `source:cc5_plugin/CC5Bridge/cc5_studio_workflow_page.py`
61. cc5_wait — `source:tools/cc5_wait.py`
62. cc5_wardrobe_autoplan — `source:tools/cc5_wardrobe_autoplan.py`
63. cc5_wardrobe_lock — `source:tools/cc5_wardrobe_lock.py`
64. cc5call — `source:tools/garment_pipeline/cc5call.py`
65. cc5util — `source:tools/garment_pipeline/cc5/cc5util.py`
66. character_lookbook — `source:tools/character_lookbook.py`
67. comfy — `source:tools/garment_pipeline/comfy.py`
68. common — `source:tools/garment_pipeline/blender/common.py`
69. compare_raw — `source:tools/garment_pipeline/blender/compare_raw.py`
70. concept — `source:tools/garment_pipeline/concept.py`
71. decimate — `source:tools/garment_pipeline/decimate.py`
72. design_outfits — `source:tools/design_outfits.py`
73. dot_status_report — `source:tools/dot_status_report.py`
74. export_open — `source:tools/export_open.py`
75. export_tpose — `source:tools/garment_pipeline/cc5/export_tpose.py`
76. fabric_onto_garment — `source:tools/fabric_onto_garment.py`
77. fit_arms — `source:tools/garment_pipeline/fit_arms.py`
78. fix_cloth — `source:tools/garment_pipeline/cc5/fix_cloth.py`
79. flow_evidence — `source:tools/garment_pipeline/flow_evidence.py`
80. flow_preview — `source:tools/garment_pipeline/flow_preview.py`
81. flow_substeps — `source:tools/garment_pipeline/flow_substeps.py`
82. folder_sheets — `source:tools/folder_sheets.py`
83. front_view — `source:tools/garment_pipeline/cc5/front_view.py`
84. garment_3d — `source:tools/garment_3d.py`
85. garment_3d_retry — `source:tools/garment_3d_retry.py`
86. garment_checklist — `source:tools/garment_pipeline/garment_checklist.py`
87. gen_fabrics — `source:tools/gen_fabrics.py`
88. gen_faces — `source:tools/gen_faces.py`
89. gen_garment_image — `source:tools/gen_garment_image.py`
90. hair_quality_gate — `source:tools/hair_quality_gate.py`
91. hair_sheets — `source:tools/hair_sheets.py`
92. hunyuan — `source:tools/garment_pipeline/hunyuan.py`
93. hunyuan_vb — `source:tools/garment_pipeline/hunyuan_vb.py`
94. inflate_push — `source:tools/garment_pipeline/blender/inflate_push.py`
95. install — `source:tools/install.py`
96. job_state — `source:tools/job_state.py`
97. job_tidy — `source:tools/job_tidy.py`
98. load_cc5_studio — `source:cc5_plugin/CC5Bridge/load_cc5_studio.py`
99. main — `source:cc5_plugin/CC5Bridge/main.py`
100. make_garment — `source:tools/garment_pipeline/make_garment.py`
101. make_skirt — `source:tools/garment_pipeline/blender/make_skirt.py`
102. make_weightmap — `source:tools/garment_pipeline/blender/make_weightmap.py`
103. new_hair — `source:tools/new_hair.py`
104. organize_story_folders — `source:tools/organize_story_folders.py`
105. outfit_flow — `source:tools/garment_pipeline/outfit_flow.py`
106. paint_burn_scar — `source:tools/paint_burn_scar.py`
107. paint_garment — `source:tools/paint_garment.py`
108. place — `source:tools/garment_pipeline/place.py`
109. place_lower — `source:tools/garment_pipeline/place_lower.py`
110. plan — `source:tools/plan.py`
111. pose_arms — `source:tools/garment_pipeline/cc5/pose_arms.py`
112. prep_body — `source:tools/garment_pipeline/cc5/prep_body.py`
113. prepare_weave — `source:tools/garment_pipeline/prepare_weave.py`
114. probe_save — `source:tools/garment_pipeline/cc5/probe_save.py`
115. progress — `source:tools/progress.py`
116. progress_widget — `source:tools/progress_widget.py`
117. push_layers — `source:tools/garment_pipeline/blender/push_layers.py`
118. push_to_drive — `source:tools/push_to_drive.py`
119. qc_on_body — `source:tools/garment_pipeline/blender/qc_on_body.py`
120. qc_outfit — `source:tools/garment_pipeline/blender/qc_outfit.py`
121. quad_remesh — `source:tools/garment_pipeline/blender/quad_remesh.py`
122. quad_remesh2 — `source:tools/garment_pipeline/blender/quad_remesh2.py`
123. qwen_edit — `source:tools/garment_pipeline/qwen_edit.py`
124. read_labeled_base_color — `source:tools/garment_pipeline/cc5/read_labeled_base_color.py`
125. redress — `source:tools/redress.py`
126. rehair_story — `source:tools/rehair_story.py`
127. render_adult_rest — `source:tools/render_adult_rest.py`
128. render_body_ref — `source:tools/garment_pipeline/blender/render_body_ref.py`
129. render_list — `source:tools/render_list.py`
130. render_queue — `source:tools/render_queue.py`
131. save_new — `source:tools/garment_pipeline/cc5/save_new.py`
132. scar_overlay — `source:tools/scar_overlay.py`
133. search_hair_catalog — `source:tools/search_hair_catalog.py`
134. set_body_morphs — `source:tools/garment_pipeline/cc5/set_body_morphs.py`
135. set_channel_tiling_ui — `source:tools/garment_pipeline/cc5/set_channel_tiling_ui.py`
136. set_physics — `source:tools/garment_pipeline/cc5/set_physics.py`
137. smooth_kid — `source:tools/smooth_kid.py`
138. snug_fit — `source:tools/garment_pipeline/snug_fit.py`
139. start_cc5 — `source:tools/start_cc5.py`
140. studio_tool_select — `mcp:story:studio_tool_select`
141. tidmunz_ref — `source:tools/garment_pipeline/tidmunz_ref.py`
142. tightfit — `source:tools/garment_pipeline/tightfit.py`
143. tile_texture — `source:tools/garment_pipeline/tile_texture.py`
144. trellis — `source:tools/garment_pipeline/trellis.py`
145. try_garment — `source:tools/try_garment.py`
146. upload_3_verified_avatars_only_to_drive — `source:tools/upload_3_verified_avatars_only_to_drive.py`
147. verify_cc5_studio — `source:cc5_plugin/CC5Bridge/verify_cc5_studio.py`
148. verify_labeled_base_color — `source:tools/garment_pipeline/verify_labeled_base_color.py`
149. villager_outfit — `source:tools/villager_outfit.py`
150. wardrobe_find — `source:tools/wardrobe_find.py`
151. wear_placed — `source:tools/garment_pipeline/cc5/wear_placed.py`
152. wear_workflow — `source:tools/garment_pipeline/wear_workflow.py`
153. กระดุม 3D / ขอบมน / รูร้อยด้าย — `button-mesh`
154. ขยาย UV เป็น 4K — `uv-upscale`
155. คืนป้าย UV และตรวจ 4K — `uv-finish`
156. ซ่อมฟิต / หลายท่า — `cc5-repair`
157. ตรวจ/ดันชั้นผ้า — `layer-push`
158. ประกอบและเทียบ Texture — `uv-apply`
159. วัสดุผ้า PBR / Roughness — `fabric-pbr`
160. สร้างตัวละคร · ตรวจ FBX ก่อนเริ่ม — `cc5-character-fbx`
161. ส่ง UV ที่ยืนยันแล้วให้ GPT — `uv-gpt`
162. ส่งออก iAvatar ที่อนุมัติ — `cc5-export`
163. หาตำแหน่งและจำนวนกระดุมเดิม — `button-detect`
164. เกลี่ยผิวหลังดันออก — `smooth-push`
165. เก็บความเรียบและ bake รายละเอียด — `surface-bake`
166. เชื่อมคู่ตะเข็บจริง — `seam-weld`
167. แก้ UV layout ใน Blender — `uv-roundtrip`
168. แต่ง UV วัสดุจริงผ่าน AI — `uv-texture`

## มือ / นิ้ว / จุดสัมผัส (4)
169. Anatomy Check · Angelo — `angelo-anatomy-check`
170. Hand Contact · Angelo — `angelo-hand-contact`
171. ทะเบียนเครื่องมือ Blender Studio — `blender-tools`
172. ท่ามือ CC5 — `cc5-hand-poses`

## โมชั่น / ท่าทาง (7)
173. Actor Pose · แก้ท่าด้วย Python — `mcp:story:actor-pose`
174. Angelo / Kimodo Motion — `angelo-motion`
175. Mixamo · ค้นหาและดาวน์โหลดโมชั่น FBX — `mixamo-library`
176. rgb_mocap — `mcp:story:rgb_mocap`
177. คลิปวิดีโอ → โมชั่น · ExMR — `angelo-clip-motion`
178. ตรวจท่า 5 มุม · iClone — `mcp:story:iclone-pose-views`
179. โมชั่นโค้ด · Code Motion — `code-motion`

## หน้า / ปาก / ลิปซิงก์ (2)
180. Building Tools — `build-building-tools`
181. cc5_face_queue — `source:tools/cc5_face_queue.py`

## กล้อง (3)
182. Camera Check · Angelo — `angelo-camera-check`
183. Camera Motion · ขยับกล้องด้วย Python — `mcp:story:camera-motion`
184. Memory · Shot List — `studio-shot-memory`

## แสง (5)
185. AI Video Enhance · SkinContrast + Detail — `ai-video-enhance`
186. Unreal Preset · Lumen · โทนหลัก — `unreal-preset-lumen`
187. Unreal Preset · iClone Match · ทดลอง — `unreal-preset-iclone`
188. iClone Look Match — `angelo-look-match`
189. iClone Look Match · แสงต่อเนื่อง — `build-lookmatch`

## ตรวจงาน / ภาพตรวจ (13)
190. Angelo Python · สร้างบ้าน / ห้อง / ห้าง — `build-angelo-python`
191. FormFrame · Renderless 3D QA — `formframe`
192. FormFrame · ตรวจโมเดลและสเกล — `build-prop-qa`
193. Python Bridge (ตรวจสถานะ) — `cc5-bridge`
194. Selection Anchor · จับจุดจากของที่เลือกใน iClone — `mcp:story:selection-anchor`
195. ambientCG · วัสดุ PBR — `build-ambientcg`
196. cc5_sleeve_elastic_check — `source:cc5_plugin/CC5Bridge/cc5_sleeve_elastic_check.py`
197. cc5_sleeve_rig_check — `source:cc5_plugin/CC5Bridge/cc5_sleeve_rig_check.py`
198. central_work_standard — `mcp:story:central_work_standard`
199. snap_current — `mcp:story:snap_current`
200. ตรวจ Mesh — `mesh-quality`
201. ตรวจวิดีโอทุกเฟรมหลัง Render — `video-all-frame-review`
202. ทำวิดีโอพรีวิวสำหรับตรวจ — `angelo-review-preview`

## เซฟ / เรนเดอร์ / ส่งออก (2)
203. Angelo Render • AI / EEVEE V4 — `angelo-render`
204. angelo_render — `mcp:story:angelo_render`

## อื่น ๆ / ระบบ (4)
205. Sverchok — `build-sverchok`
206. plugin_capabilities — `mcp:story:plugin_capabilities`
207. skill_info — `mcp:story:skill_info`
208. version — `mcp:story:version`
