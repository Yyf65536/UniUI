const fs = require("node:fs");
const path = require("node:path");

async function withRunnerGuard(runnerDirectory, operation) {
  const lock = path.resolve(runnerDirectory, ".uniui-render.lock");
  // Do not steal a lock or reuse a server belonging to another experiment.
  const fd = fs.openSync(lock, "wx");
  fs.writeSync(fd, String(process.pid));
  fs.closeSync(fd);
  try {
    return await operation();
  } finally {
    fs.unlinkSync(lock);
  }
}

module.exports = { withRunnerGuard };
