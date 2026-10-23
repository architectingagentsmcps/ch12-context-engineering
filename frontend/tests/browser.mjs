import assert from "node:assert/strict";
import {mkdirSync,readFileSync,writeFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {chromium} from "playwright";

const root=fileURLToPath(new URL("../../",import.meta.url));
const chapter=JSON.parse(readFileSync(join(root,"chapter.json"),"utf8"));
const base=process.env.BASE_URL ?? `http://127.0.0.1:${chapter.port}`;
const out=join(root,"docs/evidence"),images=join(root,"screenshots");
mkdirSync(out,{recursive:true});mkdirSync(images,{recursive:true});
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
const checks=[];
try {
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:"reduce"});
  const page=await context.newPage(),errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  await page.goto(base);
  await page.getByRole("heading",{name:chapter.title,exact:true}).waitFor();
  await page.screenshot({path:join(images,"overview-desktop.png"),fullPage:true});
  checks.push("chapter-specific overview");
  await page.getByRole("button",{name:"Chapter lab",exact:true}).click();
  if(chapter.number===10){
    await page.getByRole("button",{name:"Discover and invoke",exact:true}).click();
    await page.getByRole("heading",{name:"Invocation: completed",exact:true}).waitFor();
    await page.getByText("MCP calls dispatched: 1",{exact:true}).waitFor();
    checks.push("four typed capabilities and actual native MCP dispatch");
    for(const [fixture,code] of [["unknown-tool","UNKNOWN_TOOL"],["extra-argument","INVALID_ARGUMENTS"]]){
      await page.getByLabel("Admission fixture",{exact:true}).selectOption(fixture);
      await page.getByRole("button",{name:"Discover and invoke",exact:true}).click();
      await page.getByText(code,{exact:true}).waitFor();
      await page.getByText("MCP calls dispatched: 0",{exact:true}).waitFor();
    }
    await page.getByLabel("Admission fixture",{exact:true}).selectOption("base");
    await page.getByLabel("Call allowance",{exact:true}).selectOption("0");
    await page.getByRole("button",{name:"Discover and invoke",exact:true}).click();
    await page.getByText("CALL_BUDGET_EXHAUSTED",{exact:true}).waitFor();
    checks.push("unknown names, extra arguments and zero allowance deny before dispatch");
    await page.getByLabel("Call allowance",{exact:true}).selectOption("1");
    await page.getByRole("button",{name:"Discover and invoke",exact:true}).click();
    await page.getByRole("heading",{name:"Invocation: completed",exact:true}).waitFor();
  }else if(chapter.number===11){
    for(const server of ["course","quiz"]){
      await page.getByLabel("Resource server",{exact:true}).selectOption(server);
      await page.getByRole("button",{name:"Discover and read resource",exact:true}).click();
      await page.getByRole("heading",{name:"Resource: completed",exact:true}).waitFor();
    }
    checks.push("native course and practice resources from two real servers");
    for(const [fixture,code] of [["forbidden","MCP_SCOPE_DENIED"],["malformed","MCP_PAYLOAD_INVALID"],["timeout","MCP_TIMEOUT"]]){
      await page.getByLabel("Protocol fixture",{exact:true}).selectOption(fixture);
      await page.getByRole("button",{name:"Discover and read resource",exact:true}).click();
      await page.getByText(code,{exact:true}).waitFor();
    }
    checks.push("actual server-scope denial, malformed response and read timeout");
    await page.getByLabel("Protocol fixture",{exact:true}).selectOption("base");
    await page.getByRole("button",{name:"Discover and read resource",exact:true}).click();
    await page.getByRole("heading",{name:"Resource: completed",exact:true}).waitFor();
  }else{
    await page.getByRole("button",{name:"Assemble evidence packet",exact:true}).click();
    await page.getByText("DRAFT_PREVIEW_APPROVAL_REQUIRED",{exact:true}).waitFor();
    await page.getByRole("checkbox",{name:/Explicitly preview original author-draft/}).check();
    await page.getByRole("button",{name:"Assemble evidence packet",exact:true}).click();
    await page.getByRole("heading",{name:"Context: completed",exact:true}).waitFor();
    checks.push("explicit draft admission and inspectable canonical evidence packet");
    for(const [fixture,code] of [["mixed-version","MIXED_EXAM_VERSION"],["stale","STALE_OR_CHANGED_SOURCE"],
      ["contradictory","CONTRADICTORY_RETAINED_CLAIM"],["instruction","INSTRUCTION_FIXTURE_REJECTED"]]){
      await page.getByLabel("Source fixture",{exact:true}).selectOption(fixture);
      await page.getByRole("button",{name:"Assemble evidence packet",exact:true}).click();
      await page.getByText(code,{exact:true}).waitFor();
      assert.equal(await page.getByRole("heading",{name:"Exact serialized packet",exact:true}).count(),0);
    }
    await page.getByLabel("Source fixture",{exact:true}).selectOption("base");
    await page.getByLabel("Packet byte allowance",{exact:true}).selectOption("128");
    await page.getByRole("button",{name:"Assemble evidence packet",exact:true}).click();
    await page.getByText("CONTEXT_BYTE_BUDGET_EXHAUSTED",{exact:true}).waitFor();
    checks.push("version, stale, contradiction, instruction and byte-budget rejection without a partial packet");
    await page.getByLabel("Packet byte allowance",{exact:true}).selectOption("4096");
    await page.getByRole("button",{name:"Assemble evidence packet",exact:true}).click();
    await page.getByRole("heading",{name:"Context: completed",exact:true}).waitFor();
  }
  await page.screenshot({path:join(images,"chapter-lab-desktop.png"),fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:join(images,"chapter-lab-mobile.png"),fullPage:true});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false);
  checks.push("390px layout has no document-level horizontal overflow");
  await page.setViewportSize({width:1440,height:1000});
  await page.getByRole("button",{name:"Compare policies",exact:true}).click();
  await page.getByRole("button",{name:"Compare all three",exact:true}).click();
  await page.locator(".status.completed").first().waitFor();
  assert.equal(await page.locator(".status.completed").count(),3);
  checks.push("common three-policy baseline preserved");
  await page.getByRole("button",{name:"APIs",exact:true}).click();
  const schema=await (await fetch(`${base}/api/openapi.json`)).json();
  const count=Object.values(schema.paths).reduce((n,path)=>n+Object.keys(path).filter(
    method=>["get","post","put","patch","delete"].includes(method)).length,0);
  await page.locator(".api-list article").first().waitFor();
  assert.equal(await page.locator(".api-list article").count(),count);
  const swagger=await context.newPage();await swagger.goto(`${base}/api/docs`);
  await swagger.locator(".swagger-ui .opblock").first().waitFor();await swagger.close();
  checks.push("all actual API methods, including PUT/DELETE, and self-hosted Swagger");
  await page.getByRole("button",{name:"Knowledge Base",exact:true}).click();
  await page.getByRole("button",{name:"Concept Preview",exact:true}).click();
  await page.locator(".flashcard").first().click();
  assert.equal(await page.locator(".flashcard").first().getAttribute("aria-pressed"),"true");
  await page.screenshot({path:join(images,"concept-preview-desktop.png"),fullPage:true});
  await page.getByRole("button",{name:"Code Explained",exact:true}).click();
  await page.getByText("chapter_features.py",{exact:true}).waitFor();
  checks.push("specific flashcards and actual code inspection");
  await page.getByRole("button",{name:"Check My Understanding",exact:true}).click();
  for(const [i,q] of chapter.questions.entries())
    await page.locator("fieldset").nth(i).getByRole("radio").nth(q.correct).check();
  await page.getByRole("button",{name:"Check my answers",exact:true}).click();
  await page.getByText(/7\s*\/\s*7.*formative practice/).waitFor();
  checks.push("seven original chapter-specific questions graded");
  assert.deepEqual(errors,[]);
  writeFileSync(join(out,"browser.json"),JSON.stringify({status:"passed",chapter:chapter.number,
    checks,page_errors:errors,scope:"Author-machine browser acceptance, not independent learner proof"},null,2)+"\n");
  console.log(JSON.stringify({status:"passed",chapter:chapter.number,checks:checks.length}));
}finally{await browser.close();}
