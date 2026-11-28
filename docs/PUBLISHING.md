# Publishing a release

## One-time PyPI setup

1. Create the project on [pypi.org](https://pypi.org) (or use `pypi.org/manage/account/publishing/`).
2. Add a **Trusted Publisher**:
   - PyPI project: `faved-mcp`
   - Owner: `bc1pzzfnxl`
   - Repository: `faved-mcp`
   - Workflow: `release.yml`
   - Environment: `pypi`
3. In the GitHub repository, create an Actions variable `PYPI_ENABLED=true`.
   It is already set for this repository, so `pip install faved-mcp` publishes on
   every new tag.

No PyPI token is stored in the repository or in Actions secrets.

## Release

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow:

- builds the sdist and wheel (`python -m build`);
- publishes to PyPI when `PYPI_ENABLED=true`;
- attaches `dist/*` to the GitHub release;
- builds `linux/amd64` and `linux/arm64` images and pushes
  `ghcr.io/bc1pzzfnxl/faved-mcp:v0.1.0` and `:latest`.

If PyPI is not configured yet, users can still install the wheel attached to the
GitHub release:

```bash
pip install https://github.com/bc1pzzfnxl/faved-mcp/releases/download/v0.1.0/faved_mcp-0.1.0-py3-none-any.whl
```

## Docker image

The release image is the all-in-one layer: `denho/faved` + Apache + the MCP
server. The base is pinned in the `Dockerfile` and can be overridden with
`--build-arg BASE_IMAGE=...` for a patched Faved.

## Versioning

- `0.x` while the Faved API surface is still settling.
- Tool additions are minor bumps; behaviour or contract changes are minor bumps
  with a `CHANGELOG` entry; breaking changes wait for `1.0`.
- Update `CHANGELOG.md` and `pyproject.toml` together, then tag.
