// Checks contracts/openapi.json with the rules in redocly.yaml. A warning fails too.
import console from "node:console";
import process from "node:process";
import { fileURLToPath, URL } from "node:url";

import { lint, loadConfig } from "@redocly/openapi-core";

const file = (path) => fileURLToPath(new URL(`../${path}`, import.meta.url));

const config = await loadConfig({ configPath: file("redocly.yaml") });
const problems = await lint({ ref: file("contracts/openapi.json"), config });
for (const { severity, ruleId, message, location } of problems)
  console.error(
    `${severity} ${ruleId}: ${message} ${location[0]?.pointer ?? ""}`,
  );
if (problems.length > 0) process.exitCode = 1;
else console.log("The contract has no problems.");
