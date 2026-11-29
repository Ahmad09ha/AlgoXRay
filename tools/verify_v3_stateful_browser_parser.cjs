// Projection regression for exact large integers and stateful constraints.
// No DOM, external source text, model or server required.
const assert = require("node:assert/strict");
global.window = {};
require("../web/static/v4-review-form.js");
const api = window.AlgoXRayReviewForm;
const int = (name,min,max,extra={}) => ({name,kind:"int",min,max,...extra});
const base = (fields,lines,extra={}) => ({schema_version:2,fields,lines,...extra});
const decimal=base([{name:"n",kind:"word",min:1,max:19,alphabet:"0123456789",decimal_min:"1",decimal_max:"1000000000000000000"}],[["n"]]);
const steps=base([int("n",2,1000000000),int("k",1,50,{positive_steps_from:"n"})],[["n","k"]]);
const flow=base([int("a",0,1000,{flow_role:"out"}),int("b",0,1000,{flow_role:"in"})],[["a","b"]],{repeat:{min:2,max:1000}});
for(const [m,valid,invalid] of [
 [decimal,["1","9007199254740993","999999999999999999","1000000000000000000"],["01","0","1000000000000000001","9999999999999999999"]],
 [steps,["1000000000 9","999999999 50","2 1"],["1000000000 10","2 2","999999999 51"]],
 [flow,["2\n0 0\n0 0","4\n0 3\n2 5\n4 2\n4 0","1000\n"+("0 1000\n".repeat(500))+("1000 0\n".repeat(500))],["2\n1 0\n0 1","2\n0 2\n1 0","2\n0 1\n1 1"]]
]){
 for(const raw of valid){const parsed=api.parse(m,raw);assert.deepEqual(api.parse(m,api.format(m,parsed)),parsed);if(m===decimal)assert.equal(parsed.n,raw);}
 for(const raw of invalid)assert.throws(()=>api.parse(m,raw));
}
console.log("All exact decimal and stateful browser parser cases passed.");
