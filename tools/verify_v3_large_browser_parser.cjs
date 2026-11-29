// Browser review-form capacity regression, without loading a 100k-row DOM.
const assert=require("node:assert/strict");
global.window={};require("../web/static/v4-review-form.js");
const api=window.AlgoXRayReviewForm;
const large={schema_version:2,fields:[{name:"n",kind:"int",min:1,max:150000},{name:"a",kind:"ints",min:1,max:1000000000,length_from:"n"}],lines:[["n"],["a"]]};
const n=150000,raw=n+"\n"+("1000000000 ".repeat(n-1))+"1000000000\n";
const c=api.parse(large,raw);
assert.equal(c.a.length,n);assert.equal(c.a[n-1],1000000000);
assert.deepEqual(api.parse(large,api.format(large,c)),c);
assert.throws(()=>api.parse(large,"150001\n1"));
assert.throws(()=>api.parse(large,"2\n1 1000000001"));
const repeated={schema_version:2,fields:[{name:"magnet",kind:"word",min:2,max:2,choices:["01","10"]}],lines:[["magnet"]],repeat:{min:1,max:100000}};
const tokens=api.parse(repeated,"100000\n"+"01\n10\n".repeat(50000));
assert.equal(tokens.cases.length,100000);assert.equal(tokens.cases[0].magnet,"01");assert.equal(tokens.cases[99999].magnet,"10");
assert.deepEqual(api.parse(repeated,api.format(repeated,tokens)),tokens);
assert.throws(()=>api.parse(repeated,"1\n00"));
console.log("Large browser form parse/format: 150000 integers and 100000 exact tokens passed.");
