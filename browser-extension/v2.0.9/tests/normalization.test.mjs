import test from "node:test";
import assert from "node:assert/strict";
import * as C from "../lib/checker.js";

test("normalizeHost lowercases, strips trailing dots and one leading www.", () => {
  assert.equal(C.normalizeHost("WWW.Example.COM."), "example.com");
  assert.equal(C.normalizeHost("example.com.."), "example.com");
  assert.equal(C.normalizeHost("  Example.com  "), "example.com");
  assert.equal(C.normalizeHost("www.www.example.com"), "www.example.com");
  assert.equal(C.normalizeHost("wwexample.com"), "wwexample.com");
});

test("parseTarget handles full URLs, bare domains, ports, userinfo, paths", () => {
  assert.deepEqual(pick(C.parseTarget("https://Example.com/Path/")), { host: "example.com", path: "/path" });
  assert.deepEqual(pick(C.parseTarget("example.com")), { host: "example.com", path: "" });
  assert.deepEqual(pick(C.parseTarget("http://user:pw@a.com:8080/P")), { host: "a.com", path: "/p" });
  assert.deepEqual(pick(C.parseTarget("example.com:8443/x")), { host: "example.com", path: "/x" });
  assert.deepEqual(pick(C.parseTarget("https://example.com./")), { host: "example.com", path: "" });
  assert.deepEqual(pick(C.parseTarget("https://EXAMPLE.com../x")), { host: "example.com", path: "/x" });
  assert.deepEqual(pick(C.parseTarget("HTTPS://WWW.Example.COM")), { host: "example.com", path: "" });
});

test("parseTarget converts internationalized names to punycode", () => {
  assert.equal(C.parseTarget("https://Exämple.com/").host, "xn--exmple-cua.com");
  assert.equal(C.parseTarget("exämple.com").host, "xn--exmple-cua.com");
});

test("parseTarget decodes percent-encoded paths and lowercases them", () => {
  assert.equal(C.parseTarget("https://sites.google.com/Foo%2DBar/Baz/").path, "/foo-bar/baz");
});

test("parseTarget marks non-web schemes unsupported and junk as null", () => {
  for (const s of ["chrome://extensions", "about:blank", "file:///etc/hosts", "chrome-extension://abc/popup.html"]) {
    assert.equal(C.parseTarget(s).unsupported, true, s);
  }
  assert.equal(C.parseTarget(""), null);
  assert.equal(C.parseTarget("   "), null);
  assert.equal(C.parseTarget("not a url"), null);
});

test("hostChain walks the subdomain chain from most specific to registrable, never single labels", () => {
  assert.deepEqual(C.hostChain("a.b.bad.xyz"), ["a.b.bad.xyz", "b.bad.xyz", "bad.xyz"]);
  assert.deepEqual(C.hostChain("WWW.Login.Bad.XYZ."), ["login.bad.xyz", "bad.xyz"]);
  assert.deepEqual(C.hostChain("bad.xyz"), ["bad.xyz"]);
  assert.deepEqual(C.hostChain("localhost"), []);
});

test("hostChain does not walk parents of IP addresses", () => {
  assert.deepEqual(C.hostChain("102.220.160.214"), ["102.220.160.214"]);
  assert.deepEqual(C.hostChain("[::1]"), ["[::1]"]);
  assert.equal(C.isIpAddress("102.220.160.214"), true);
  assert.equal(C.isIpAddress("example.com"), false);
});

test("pathCandidates lists path prefixes most specific first, on segment boundaries", () => {
  assert.deepEqual(C.pathCandidates("sites.google.com", "/a/b/c"), ["sites.google.com/a/b/c", "sites.google.com/a/b", "sites.google.com/a"]);
  assert.deepEqual(C.pathCandidates("sites.google.com", ""), []);
});

test("levenshtein distances", () => {
  assert.equal(C.levenshtein("phantom", "phantom"), 0);
  assert.equal(C.levenshtein("phantom", "phanton"), 1);
  assert.equal(C.levenshtein("", "abc"), 3);
});

function pick(p) { return { host: p.host, path: p.path }; }
