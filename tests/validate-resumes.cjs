const { readFileSync } = require("node:fs");
const { validate } = require("@jsonresume/schema");

for (const path of process.argv.slice(2)) {
  const resume = JSON.parse(readFileSync(path, "utf8"));
  validate(resume, (errors, valid) => {
    if (!valid) {
      for (const error of errors) {
        console.error(path, error.property, error.message);
      }
      process.exitCode = 1;
    }
  });
}
