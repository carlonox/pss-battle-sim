# ADR-001: Serve the HTML visualizer from Docker

## Status
Accepted

## Date
2026-11-29

## Context

The battle engine writes a static `visualizer.html` after a CLI run. The
Windows GUI cannot run in a Linux container, but the HTML replay can. We need a
repeatable way to run a battle and open the result in a browser without
installing Python on the host.

## Decision

Use one `python:3.11-slim` container. Its entrypoint runs the existing CLI to
produce `out/docker/`, then serves that directory with Python's standard
`http.server`. The image contains code, scenarios and the `data/cache` snapshot;
`out/docker` is the only host bind mount, but the container itself is not run
with a read-only root filesystem. Game client files are not part of the
image and are not needed at runtime.

## Alternatives Considered

### Serve the visualizer from the host
- Pros: no image build.
- Rejected: requires host Python/PATH knowledge and does not prove the
  containerized path.

### Add nginx or another web server image
- Pros: production-grade static serving.
- Rejected: the visualizer is a local, single-user artifact; a second image and
  dependency add no value here.

### Dockerize the Windows GUI
- Pros: one interface for everything.
- Rejected: this host runs Linux containers; a Windows `.exe` cannot execute.

### Serve from the CLI process
- Pros: one process.
- Rejected: couples simulation output to HTTP lifecycle and makes failure
  handling less clear.

## Consequences

- The data cache must exist before the image is built; the entrypoint fails
  fast with a fetch instruction if it is missing at runtime.
- The container runs one battle at startup, then serves static files. Restart
  it to run another scenario.
- The service is for local use; there is no authentication or multi-user
  isolation.
- The simulation core remains independent of Docker and of the HTTP server.
