const assert=require('node:assert/strict');
const {inspect}=require('./used_fonts.cjs');
function run(expected,actual,name=0,nested=[]){
 return {expected,fonts:actual.map(([familyName,glyphCount])=>({familyName,glyphCount})),
     run:name,page:2,node:'item-'+name,child:name>0,nested};
}
const states=rows=>inspect(rows).map(x=>[x.node,x.state]);
assert.deepEqual(states([run('Arial',[['Arial',2]]),{...run('Arial',[['Microsoft YaHei',3]],1),child:false}]),[['item-1','substituted']]);
assert.deepEqual(states([run('Arial',[['Arial',2],['Microsoft YaHei',3]])]),[['item-0','mixed']]);
assert.deepEqual(states([run('Arial',[['Arial',2],['Microsoft YaHei',3]],0,[1]),
 run('微软雅黑',[['Microsoft YaHei',3]],1)]),[]);
assert.deepEqual(states([run('Arial',[['Arial',2],['Microsoft YaHei',6]],0,[1]),
 run('微软雅黑',[['Microsoft YaHei',3]],1)]),[['item-0','mixed']]);
assert.deepEqual(states([run('Arial',[['Arial',1],['Microsoft YaHei',3]],0,[1]),
 run('微软雅黑',[['Microsoft YaHei',3],['Arial',2]],1,[2]),run('Arial',[['Arial',2]],2)]),[]);
for(const [cn,en] of [['宋体','SimSun'],['新宋体','NSimSun'],['楷体','KaiTi'],['微软雅黑','Microsoft YaHei']]){
 for(const [x,y] of [[cn,en],[en,cn]])assert.deepEqual(states([run(x,[[y,4]])]),[]);
}
for(const [x,y] of [['SimSun','NSimSun'],['宋体','新宋体'],['微软雅黑','Microsoft YaHei UI'],['Arial','Arial Black']])
 assert.deepEqual(states([run(x,[[y,4]])]),[['item-0','substituted']]);
assert.deepEqual(states([run('Test Family',[['Test Family Thin',1]])]),[['item-0','check-name']]);
assert.deepEqual(states([run('Arial',[['Arial',1]],0,[7])]),[['item-0','unmeasured']]);
console.log('Glyph counts, nested runs, localized names and false substring matches passed.');
