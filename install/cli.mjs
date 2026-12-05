#!/usr/bin/env node
import { main } from "./install.mjs";

process.exitCode = main(process.argv.slice(2));
