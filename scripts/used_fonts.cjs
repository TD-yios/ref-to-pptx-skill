// Chromium reports glyph counts on an SVG text node including the direct text
// of each immediate tspan. Subtract those glyph counts, never the whole family:
// the same fallback might occur in the parent's remaining text as well.
'use strict';
// Localized family-name pairs verified in the same face's OpenType name
// records (IDs 1/16). They describe identities, never font preferences.
const localized=new Map(Object.entries({
 '微软雅黑':'microsoftyahei','微软雅黑light':'microsoftyaheilight','微軟正黑體':'microsoftjhenghei',
 '宋体':'simsun','新宋体':'nsimsun','黑体':'simhei','楷体':'kaiti','仿宋':'fangsong','等线':'dengxian'
}));
const families=new Set([...localized.values(),'microsoftyaheiui','microsoftjhengheiui','arial','arialblack']);
function canonical(name){
 const token=String(name||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
 return localized.get(token)||token;
}
function relation(font,wanted){
 const family=canonical(font.familyName),post=canonical(font.postScriptName);
 if(!wanted)return 'different';
 if(family===wanted||post===wanted)return 'same';
 if(families.has(wanted)&&families.has(family))return 'different';
 // Substrings alone cannot establish a family. A reported style suffix on
 // an unknown face can still be genuine, so expose ambiguity for inspection.
 return family.includes(wanted)||post.includes(wanted)?'check-name':'different';
}
function directFonts(row,all){
 if(!row.nested?.length)return row.fonts;
 const children=row.nested.map(index=>all.get(index));
 if(children.some(v=>!v?.fonts?.length))return null;
 const key=f=>JSON.stringify([f.familyName,f.postScriptName,!!f.isCustomFont]);
 const used=new Map();
 for(const child of children)for(const f of child.fonts){
  const id=key(f);
  used.set(id,(used.get(id)||0)+f.glyphCount);
 }
 const result=[];
 for(const font of row.fonts){
  const id=key(font), own=font.glyphCount-(used.get(id)||0);
  used.delete(id);
  if(!Number.isInteger(own)||own<0)return null;
  if(own)result.push({...font,glyphCount:own});
 }
 if(used.size||!result.length)return null;
 return result;
}
function inspect(rows){
 const lookup=new Map();
 // Parents precede children in DOM order. Solve the innermost spans first.
 for(let i=rows.length-1;i>=0;i--){
  const row=rows[i];
  lookup.set(row.run,{fonts:directFonts(row,lookup)});
 }
 const notes=[];
 for(const row of rows){
  const {page,node,expected}=row,wanted=canonical(expected),{fonts}=lookup.get(row.run);
  const names=(fonts||[]).map(f=>relation(f,wanted));
  let state=null;
  if(!fonts||(!fonts.length&&row.child))state='unmeasured';
  else if(!names.includes('same'))state=names.includes('check-name')?'check-name':'substituted';
  else if(names.some(n=>n!=='same'))state='mixed';
  if(state)notes.push({page,node,expected,state,actual:(fonts||row.fonts).map(f=>f.familyName)});
 }
 return notes;
}
module.exports={directFonts,inspect};
