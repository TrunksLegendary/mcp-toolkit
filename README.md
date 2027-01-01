# MCP Toolkit

Three small [Model Context Protocol](https://modelcontextprotocol.io/) servers: one I use as a utility and two for learning how MCP works.

## desktop-organizer

A Python server that lets an AI assistant look through and tidy up one folder. It can list files, search by name or content, find duplicates, read and write text files, and move or delete things.

Everything is limited to the folder in `MCP_ROOT_DIR` (your Documents folder if you don't set it). Paths that lead outside it are refused. Moving and deleting only show what would happen unless the caller passes `dry_run=false`, and the root folder itself can't be moved or deleted.

```bash
pip install "mcp[cli]<2"
MCP_ROOT_DIR=/path/to/folder python -m mcp run desktop-organizer/desktop_organizer.py
```

## ts-hello-server

About the smallest TypeScript server you can write with the official SDK. It has one tool, `hello`.

```bash
cd ts-hello-server
npm install
npm start
```

## weather-example

US weather alerts and forecasts from the National Weather Service. **This one isn't my design.** It closely follows Anthropic's [MCP quickstart](https://modelcontextprotocol.io/docs/develop/build-server), and I kept it here as a reference.

```bash
cd weather-example
uv sync
uv run weather.py
```

All three talk over stdio, so if you start one by hand it will sit there waiting for a client.

## License

MIT, see [LICENSE](LICENSE). The weather example is based on code from the [MCP quickstart repo](https://github.com/modelcontextprotocol/quickstart-resources), which has its own license.
