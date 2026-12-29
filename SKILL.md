---
name: ref-to-pptx
description: Create or revise editable PowerPoint presentations from a slide screenshot, PDF, PPTX, or a brief without a visual reference. Adapt layouts to the content, preview in HTML, export editable PPTX with PPT Master, and verify the exported slides.
license: MIT
---

# Ref to PPTX

Build each page around the actual content in a coherent visual language. A supplied reference governs the visual choices the user selected. For first-time setup or dependency errors, run `python scripts/setup.py --check` from the Skill directory and follow the [installation guide](README.md#安装). Use the Python interpreter reported by setup for subsequent Python commands.

## 先读委托，预判第一版会在哪里返工

新稿或大改先读[首稿取舍](references/first-draft.md)。结合用户原话、所选参考、真实材料与放映场景，找到最容易返工的一页。明确观众要看到什么、哪种做法会把它做坏，把可验证的取舍写进已有大纲。用户明确认可的同类做法可沿用，推测只能指导可撤回的选择。

先确定这次做到哪一步。**只要大纲**时，独立读原件，再复核页序、材料、讲述和设计取舍，说明以后试排要看什么，到这里交付。**需要成稿**时，继续做实页并独立读图，把最可能的那轮修改放在交付前完成。局部修订保留已定部分，不重开全套。没有试排或放映过的判断写成计划。

## 先分清模板用途和稿件类型

先按用户原话逐份判断模板用途。说「参考这份」「借一下排版」「风格像它」时，按指定方向拆解并适配新内容，可以改版式和用字。说「必须套用」「在原件里只填内容」「学校统一版式不能改」时，在原件副本上走[原生模板填充](references/local-template.md)，保留母版、版式、字体和固定对象。只指定校标、页眉、封面或某种字体时，只锁相应部分。文件是 PPTX、名称带“模板”、出自学校或由用户挑中，都不能单独决定是否锁版。

再看演示任务。本 Skill 的科研类默认指理工科科研汇报。文史哲、考古、艺术史和其他人文社科稿件，包括论文汇报、组会和答辩，默认按题材、读者与参考设计，允许在开放部分筛选字体。用户明确要求科研风格时才按科研稿处理。查过文献、有图表或需要调研都不改变分类。文科答辩可以严谨克制，无需强做海报。文旅、展览、艺术和编辑设计也可主动选字。其他常规稿件沿用既有规范。新稿在大纲里分开记录[模板用途、稿件类型和用字范围](references/font-screening.md#先判断用字范围)。明确指定的要求在所有类型中优先。

## 用户偏好：视觉效果优先

- 海报和展示页以实际渲染效果为首要目标。关键字样和叠放按画面需要选用活字、原生形状或独立字样图层。科研汇报与指定模板填充优先保证证据准确、投影可读，并保留用户要求的可编辑对象。
- 定制字形、跨行笔画或纹理入字对参考效果有影响时，试做独立艺术字层。用户明确指定生图时采用图像生成，逐字对照标准字形，检查关键笔画、边缘、透明度和与实图的叠放，再看整页实渲。用户明确要求逐项可编辑的对象仍按其要求处理。

## Start here

- Use the user's requested work directory. Otherwise [create one work subfolder](references/runtime.md#默认工作目录) under the active project root or current working directory. Keep sources and versioned reviews together and resume from that folder.
- For a **new deck or substantial visual repair**, follow the stage table below. Use the agreed brief, actual references and full delivery scope. Read the current stage and its applicable references, then hand off the saved decisions and exact local evidence.
- Build the working outline from the brief and available evidence. If the user specified material to carry over, map it to slides or speaker notes. With a topic and no user outline, develop the outline within the allowed source scope. [Content intake](references/content-intake.md#确定需要覆盖的供稿)
- For a **local edit**, reuse current SVGs, assets, notes and accepted decisions. Follow [revision and review](references/revision-and-review.md), reopen affected checks, and verify the full-deck overview.
- Use the [native template workflow](references/local-template.md) to fill a required editable template or continue a revised file. For a new deck based on a flexible reference, use the design stages even if the reference is a PPTX. The [page prototype library](references/page-prototypes.md) can supply a missing layout only where redesign is allowed.

## Production stages

导出后核对同页 HTML 和 PPTX 的实际画面。文字在文件中存在，仍可能被前景遮掉。PPT 复核清单会提示部分[放映差异和具体位置](references/first-pass-review.md#让导出稿跟上试排效果)，独立首读后再看提示。涉及异形裁切、文字穿插或跨行大字，优先用目标播放软件再看一遍。

Give each independent reviewer the [reviewer brief, score anchors and stage-specific return conditions](references/reviewer-brief.md). For a new deck, freeze the original content obligations and visual criteria before sharing the author's extraction. Budget substantial research against the final talk, then verify the chosen material in the actual slides and notes.

普通信息页逐页至少讲清 **4 项彼此独立、与本页问题有关、观众能在屏上指出的事实或关系**。参照的信息页能讲清更多时，按它实际承载的内容提高下限。一张图可以讲清多项，标签和同义复述不累计。大纲不够就回调查稿选材、补查或合页。HTML、PPTX 都由独立评审只看画面重新清点。整组再对看，固定模板可以统一，正文的读图顺序要服务当页的问题。[信息页计数、单项结果例外和逐页核读](references/content-intake.md#信息页的上屏内容与整组排法)

文字信息页还要单独验小字。看原页的哪几组字在解释成因、差异或观察方法，哪些字负责标注局部。给新页选同样有分量、能在图上指认的材料。按实际放映大小读一遍，评审须说出每组小字多教会观众什么，以及怎样从领句找到解释和对应图证。用户指出某几页太空、小字少或层级弱时，登记这些页并重审。字体专项的通过只用于字体结论。[小字选材、试排与核读](references/content-intake.md#小字怎样支撑正文)

借用整张文字页的构图时，先指出原图里什么最先吸引视线、眼睛怎样从主图走到证据。试排先做[整页盲配](references/content-intake.md#文字页参考与成稿的整页对照)，再查局部。若三张各有读法的原图都被排成「同一条标题带＋下方图文分栏」，保留正确的证据，退回重排代表页，通过后再扩全套。

信息页试排用本页真字和实际图片。把明显成组的标题、图签或数据各自定好对齐边，照顾原图有意的错落。信息页的底色默认用可见的分色、渐变、纹理或底图，校方母版、用户要求或所选原页明确指定纯色时按其要求。用原参考和全彩放映页并排核对主次比例、图文依附与底层的作用，缩小看布局，放大查字边。[字库和信息页实物验收](references/typography-and-image.md#信息页试排与放映校样)

仅在上述允许选字的范围内读[字体索引子 Skill](skills/font-index/SKILL.md)。默认使用单款下载表。仅在用户明确选择组合包扩展表后扩大范围，提供 100font 组合包入口与作者许可页，逐款核对来源、版本和本次用途。用户可提供获许的本地字体或字样作参考，不扩大范围、不上传、不据此推定使用权。授权有疑问就排除。用户拒绝全部下载时用已有获许字体，允许图形化的短标题可另绘原创透明 PNG，保留锁定和可编辑要求。在获准范围内按原字特征和文案离线广筛，看不同方向的样张、查缺字，按需取得真实字库。参考包含字体时，用原话排匿名总览交独立评审，再将入围者和落选区最强的对手放回真实页面。评审分别给「原字相似」和「新页美感与主题契合」打分，写明取舍。同类角色可沿用。指定字体和仅借配色或构图的参考按其范围处理。[选字总览与双项评审](references/font-screening.md)

| Stage | Required work and handoff |
| --- | --- |
| [Reference and content](references/stage-handoff.md#一原图与调研) | Inspect the actual selected pages and establish content evidence. For a required visual reference, the independent subagent first sees the brief and original, locates defining visual relationships, and records pass and return conditions. Approve the original study and applicable research before outline or layout decisions. |
| [Page plan](references/stage-handoff.md#二逐页设计) | Pass the outline preflight. Save the visual specification, exact page roles, copy, assets, density and reference links in the full plan. Map each distinct reference treatment to a representative page and obtain independent plan approval. |
| [Single-page trials](references/stage-handoff.md#三单页试排) | Preflight each representative page before creating its artwork, font samples, SVG or preview. Use actual content and inspect both the HTML and the exported slide. The independent reviewer gives a result for each applicable reference criterion. |
| [Expansion and delivery](references/stage-handoff.md#四扩稿与交付) | Obtain the current independent expansion approval where required. Carry tested treatments to their applicable pages. Compare each page at full size and the sequence together, then deliver the actual verified PPTX. |

Run [the stage preflight](references/runtime.md#动手前检查制作阶段) before writing the outline, starting a pilot, or building the remaining pages. Start local generators through `authoring_gate.py run`. Run the applicable check immediately before direct image tool calls. A returned or pending review stays in that stage. Keep [the subagent's complete original report for every round](references/runtime.md#逐轮评审存档和扩稿放行) together with the current source and render evidence.

## Delivery rules

- 普通正文、释文与图注按用户改字的单位分框。连续一段即使排成多行，也保留在一个可自动换行的原生文本框中。独立结论另成框，句中强调用框内格式。试排和交付都核对[段落编辑与换行](references/typography-and-image.md#段落编辑与换行)。

- Protect supplied evidence and retain asset permissions. For [AI treatment of a real subject](references/image-selection.md#现实对象的-ai-处理从实拍底图开始), supply a permitted actual photo of that subject to the editing tool.
- Keep ordinary text and required data, charts and diagrams editable. Preserve custom display lettering as a separate replaceable layer where needed for the requested visual result. Export with official PPT Master 6.9.0 or later and inspect the actual output. Add a lower-right slide number only on explicit user request.
- Deliver the PPTX, outline and readable source record, with the relevant [font-saving reminder](references/runtime.md#font-saving-reminder-at-delivery). For research, citations go in that source record by default. Keep process, evidence provenance and unrequested defensive copy off the slide. [Delivery details](references/stage-handoff.md#四扩稿与交付)
- Keep private references and extracted materials in the local project. For reusable publication, follow [privacy and attribution](references/privacy-and-attribution.md) and audit pixels, metadata and text.
