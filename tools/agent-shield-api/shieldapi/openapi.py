"""OpenAPI 3.0 schema for the Agent Shield API, so AI agents and MCP tools can auto-discover it."""
from .engine import ENDPOINTS, VERSION

_ERR = {"description": "Error", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}
_JSON = {"description": "OK", "content": {"application/json": {"schema": {"type": "object"}}}}


def _get(summary, params=None, desc=None):
    op = {"summary": summary, "responses": {"200": _JSON, "400": _ERR, "404": _ERR, "429": _ERR}}
    if desc:
        op["description"] = desc
    if params:
        op["parameters"] = params
    return {"get": op}


def _path_param(name, desc):
    return {"name": name, "in": "path", "required": True, "schema": {"type": "string"}, "description": desc}


def openapi_schema(port=8795):
    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Costco Cat Agent Shield API",
            "version": VERSION,
            "description": ("Read-only safety engine for AI agents, trading bots and web tools: caller reputation, "
                            "token receipts, plain-language ledger answers, trading-bot scam checks, .sol name "
                            "checks, stablecoin peg checks and Jupiter Lend liquidation health. Never send seed "
                            "phrases or private keys; they are refused. Paper research, not financial advice."),
        },
        "servers": [{"url": "http://127.0.0.1:%s" % port}],
        "paths": {
            "/health": _get("Service status, version, loaded modules and ledger stats"),
            "/v1/caller/{handle}": _get("Receipts Ledger caller reputation and scorecard",
                                        [_path_param("handle", "X handle, with or without @")]),
            "/v1/token/{query}": _get("Receipts Ledger token receipts",
                                      [_path_param("query", "$TICKER, ticker, full mint or mint prefix")]),
            "/v1/ask": _get("Ask Costco Cat plain-language answer plus structured data",
                            [{"name": "q", "in": "query", "required": True, "schema": {"type": "string", "maxLength": 500},
                              "description": "Plain question, e.g. is belemradio reliable?"}]),
            "/v1/botcheck": {"post": {
                "summary": "Fake AI Trading-Bot Detector scam-risk score",
                "requestBody": {"required": True, "content": {"application/json": {"schema": {
                    "type": "object", "required": ["input"], "properties": {
                        "input": {"type": "string", "maxLength": 4000,
                                  "description": "URL, GitHub link, handle or pasted pitch"},
                        "fetch": {"type": "boolean", "default": True,
                                  "description": "Open public links to read them (private addresses are never opened)"}}}}}},
                "responses": {"200": _JSON, "400": _ERR, "413": _ERR, "415": _ERR, "429": _ERR}}},
            "/v1/solname/{name_or_wallet}": _get(
                ".sol name resolver, lookalike check, or reverse wallet lookup",
                [_path_param("name_or_wallet", "name.sol or a public wallet address"),
                 {"name": "lookalikes", "in": "query", "required": False, "schema": {"type": "boolean", "default": True}}]),
            "/v1/peg": _get("Stablecoin peg check for all 11 tracked stablecoins"),
            "/v1/peg/{ticker_or_mint}": _get(
                "Stablecoin peg check for one ticker or mint",
                [_path_param("ticker_or_mint", "USDC, USDT, ... or a mint address"),
                 {"name": "copies", "in": "query", "required": False, "schema": {"type": "boolean", "default": True}}]),
            "/v1/lendhealth/{public_wallet}": _get(
                "Jupiter Lend liquidation health for a PUBLIC wallet",
                [_path_param("public_wallet", "Public Solana wallet address only. Seed phrases and private keys are refused.")]),
            "/openapi.json": _get("This OpenAPI schema"),
        },
        "components": {"schemas": {"Error": {
            "type": "object",
            "properties": {"ok": {"type": "boolean", "example": False},
                           "error": {"type": "object", "properties": {"code": {"type": "string"},
                                                                      "message": {"type": "string"}}}}}}},
        "x-endpoints": ENDPOINTS,
    }
