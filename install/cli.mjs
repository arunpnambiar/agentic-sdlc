#!/usr/bin/env node
import { main as gate } from "./gate.mjs";
import { main } from "./install.mjs";

const [first, ...rest] = process.argv.slice(2);
process.exitCode = first === "gate" ? gate(rest) : main(process.argv.slice(2));
