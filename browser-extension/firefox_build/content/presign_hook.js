// Costco Cat Pre-Sign Firewall v2.0.9 — MAIN-world wallet hook (read-only inspection).
// Intercepts EVM (window.ethereum, ethereum.providers, phantom.ethereum, EIP-6963, request/sendAsync/send,
// wallet_sendCalls) and Solana (window.solana, phantom.solana, solflare, Wallet Standard) signing requests
// BEFORE passing them to the wallet.
// Never reads private keys, never modifies payloads, never logs addresses or balances.
(() => {
  if (window.__CCAT_PRESIGN_HOOK_INSTALLED__) return;
  try {
    Object.defineProperty(window, "__CCAT_PRESIGN_HOOK_INSTALLED__", { value: true, configurable: false });
  } catch { /* ignore */ }

  // Capture native MAIN-world intrinsics at document_start BEFORE any page script runs.
  const nativeDefineProperty = Object.defineProperty;
  const nativeGetOwnPropertyDescriptor = Object.getOwnPropertyDescriptor;
  const nativeGetPrototypeOf = Object.getPrototypeOf;
  const nativeIsFrozen = Object.isFrozen;
  const nativeKeys = Object.keys;
  const nativeObjectCreate = Object.create;
  const nativeObjectFreeze = Object.freeze;
  const ObjectPrototype = Object.prototype;
  const nativeObjectToString = ObjectPrototype.toString;
  const nativeSymbolToPrimitive = typeof Symbol !== "undefined" && Symbol.toPrimitive ? Symbol.toPrimitive : null;
  const nativeSymbolIterator = typeof Symbol !== "undefined" && Symbol.iterator ? Symbol.iterator : null;
  const ArrayPrototype = Array.prototype;
  const nativeArrayIterator = nativeSymbolIterator && typeof ArrayPrototype[nativeSymbolIterator] === "function"
    ? ArrayPrototype[nativeSymbolIterator]
    : null;
  const nativeArrayIterProto = (() => {
    try {
      return nativeArrayIterator ? nativeGetPrototypeOf(nativeReflectApply(nativeArrayIterator, [], [])) : null;
    } catch { return null; }
  })();
  const nativeArrayIterNext = nativeArrayIterProto && typeof nativeArrayIterProto.next === "function"
    ? nativeArrayIterProto.next
    : null;
  const FunctionPrototype = Function.prototype;
  const NativeString = window.String;
  const nativeFromCharCode = String.fromCharCode;
  const nativeStringPadStart = String.prototype.padStart;
  const nativeStringSplit = String.prototype.split;
  const nativeNumberToString = Number.prototype.toString;
  const nativeNumberIsFinite = Number.isFinite;
  const nativeBigIntToString = typeof BigInt !== "undefined" ? BigInt.prototype.toString : null;
  const nativeMathMin = Math.min;
  const NativeArray = Array;
  const nativeArrayIsArray = Array.isArray;
  const NativeMap = Map;
  const NativeSet = Set;
  const NativeWeakMap = WeakMap;
  const NativeWeakSet = WeakSet;
  const NativeDate = Date;
  const NativeRegExp = RegExp;
  const nativeJsonStringify = JSON.stringify;
  const nativeJsonParse = JSON.parse;
  const nativeSetTimeout = window.setTimeout.bind(window);
  const nativeClearTimeout = window.clearTimeout.bind(window);
  const nativeDispatchEvent = EventTarget.prototype.dispatchEvent;
  const nativeAddEventListener = EventTarget.prototype.addEventListener;
  const nativeStopImmediatePropagation = Event.prototype.stopImmediatePropagation;
  const NativeCustomEvent = window.CustomEvent;
  const NativePromise = window.Promise;
  const NativeProxy = window.Proxy;
  const NativeError = window.Error;
  const nativeBtoa = window.btoa.bind(window);
  const nativeCrypto = window.crypto;
  const nativeReflectGet = Reflect.get;
  const nativeReflectOwnKeys = Reflect.ownKeys;
  const nativeReflectGetOwnPropertyDescriptor = Reflect.getOwnPropertyDescriptor;
  const nativeReflectApply = Reflect.apply;
  const nativeSetHas = Set.prototype.has;
  const nativeSetAdd = Set.prototype.add;
  const nativeSetForEach = Set.prototype.forEach;
  const nativeMapGet = Map.prototype.get;
  const nativeMapSet = Map.prototype.set;
  const nativeMapDelete = Map.prototype.delete;
  const nativeMapHas = Map.prototype.has;
  const nativeMapForEach = Map.prototype.forEach;
  const nativeWeakMapHas = WeakMap.prototype.has;
  const nativeWeakSetHas = WeakSet.prototype.has;
  const nativeWeakSetAdd = WeakSet.prototype.add;
  const nativeDateGetTime = Date.prototype.getTime;
  const nativeRegExpSourceGet = (() => {
    try {
      const d = nativeGetOwnPropertyDescriptor(RegExp.prototype, "source");
      return d && typeof d.get === "function" ? d.get : null;
    } catch { return null; }
  })();
  const nativeRegExpFlagsGet = (() => {
    try {
      const d = nativeGetOwnPropertyDescriptor(RegExp.prototype, "flags");
      return d && typeof d.get === "function" ? d.get : null;
    } catch { return null; }
  })();
  const nativeFunctionBind = Function.prototype.bind;
  const NativeArrayBuffer = ArrayBuffer;
  const nativeArrayBufferIsView = ArrayBuffer.isView;
  const NativeUint8Array = Uint8Array;
  const nativeUint8Subarray = Uint8Array.prototype.subarray;

  // v2.0.4+: never look up Function.prototype.call / .bind or Promise.prototype.then at runtime.
  // Every captured native prototype method is invoked through the captured Reflect.apply.
  const call = (fn, thisArg, ...args) => nativeReflectApply(fn, thisArg, args);
  const bind = (fn, thisArg) => nativeReflectApply(nativeFunctionBind, fn, [thisArg]);

  // v2.0.2 P1: capture native CustomEvent.prototype.detail getter + bound Crypto prototype methods
  // at document_start so a page cannot hook them later to observe/forge bridge messages.
  const nativeCustomEventDetailGet = (() => {
    try {
      const d = nativeGetOwnPropertyDescriptor(NativeCustomEvent.prototype, "detail");
      return d && typeof d.get === "function" ? d.get : null;
    } catch { return null; }
  })();
  function readEventDetail(ev) {
    if (!ev) return undefined;
    if (nativeCustomEventDetailGet) {
      try { return call(nativeCustomEventDetailGet, ev); } catch { /* fall through */ }
    }
    return ev.detail;
  }
  const nativeGetRandomValues = Crypto.prototype.getRandomValues.bind(nativeCrypto);
  const nativeRandomUUID = typeof Crypto.prototype.randomUUID === "function"
    ? Crypto.prototype.randomUUID.bind(nativeCrypto)
    : null;

  // v2.0.4: null-prototype CustomEventInit with explicit own bubbles/cancelable/composed so WebIDL
  // dictionary conversion never reads Object.prototype (page getters on bubbles etc. cannot see detail).
  function makeEventInit(detail) {
    const init = nativeObjectCreate(null);
    init.detail = detail;
    init.bubbles = false;
    init.cancelable = false;
    init.composed = false;
    return init;
  }

  // v2.0.4: null-prototype property descriptors so page-defined Object.prototype.get / set / value
  // can never break Object.defineProperty or Proxy getOwnPropertyDescriptor traps.
  function makeDataDescriptor(value, writable, configurable, enumerable) {
    const d = nativeObjectCreate(null);
    d.value = value;
    d.writable = writable;
    d.configurable = configurable;
    d.enumerable = enumerable;
    return d;
  }

  function makeAccessorDescriptor(getter, setter, configurable, enumerable) {
    const d = nativeObjectCreate(null);
    d.get = getter;
    d.set = setter;
    d.configurable = configurable;
    d.enumerable = enumerable;
    return d;
  }

  function cloneConfigurableDescriptor(d) {
    const out = nativeObjectCreate(null);
    const keys = nativeKeys(d);
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      out[k] = d[k];
    }
    out.configurable = true;
    return out;
  }

  // v2.0.6: define array elements via Object.defineProperty (null-prototype descriptor) so a page-defined
  // Array.prototype[0] setter can NEVER be invoked via [[Set]] when building argument or snapshot arrays.
  function setArrayElem(arr, idx, val) {
    nativeDefineProperty(arr, NativeString(idx), makeDataDescriptor(val, true, true, true));
  }
  function pushArrayElem(arr, val) {
    nativeDefineProperty(arr, NativeString(arr.length), makeDataDescriptor(val, true, true, true));
  }
  function makeUnserializableSentinel() {
    const o = nativeObjectCreate(null);
    nativeDefineProperty(o, "__ccat_unserializable", makeDataDescriptor(true, false, false, true));
    return o;
  }

  // v2.0.6: copy arguments into a plain array using nativeDefineProperty (immune to Symbol.iterator and Array.prototype[0] hooks).
  function copyArguments(argsObj) {
    const len = argsObj.length;
    const arr = [];
    for (let i = 0; i < len; i++) setArrayElem(arr, i, argsObj[i]);
    return arr;
  }

  // v2.0.4: recursive JSON serializer that only calls nativeJsonStringify on primitives
  // (never invokes Object.prototype.toJSON or custom .toJSON on objects/arrays).
  function safeJsonStringify(val) {
    if (val === null) return "null";
    const t = typeof val;
    if (t === "boolean") return val ? "true" : "false";
    if (t === "number") return nativeNumberIsFinite(val) ? nativeJsonStringify(val) : "null";
    if (t === "string") return nativeJsonStringify(val);
    if (t !== "object") return "null";
    if (nativeArrayIsArray(val)) {
      let out = "[";
      for (let i = 0; i < val.length; i++) {
        if (i > 0) out += ",";
        const el = val[i];
        const et = typeof el;
        if (el === undefined || et === "function" || et === "symbol") {
          out += "null";
        } else {
          out += safeJsonStringify(el);
        }
      }
      return out + "]";
    }
    const keys = nativeKeys(val);
    let out = "{";
    let first = true;
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      const v = val[k];
      const vt = typeof v;
      if (v === undefined || vt === "function" || vt === "symbol") continue;
      if (!first) out += ",";
      first = false;
      out += nativeJsonStringify(k) + ":" + safeJsonStringify(v);
    }
    return out + "}";
  }

  // v2.0.2 P2: every ccatWrapped* function is tracked so inherited (ES6 class) methods are never wrapped twice.
  const wrappedFns = new NativeWeakSet();

  const EVM_INSPECT_METHODS = new NativeSet([
    "eth_sign",
    "personal_sign",
    "eth_signMessage",
    "eth_signTypedData",
    "eth_signTypedData_v3",
    "eth_signTypedData_v4",
    "eth_sendTransaction",
    "eth_signTransaction",
    "wallet_sendCalls",
  ]);

  const SOLANA_INSPECT_METHODS = [
    "signTransaction",
    "signAllTransactions",
    "signAndSendTransaction",
    "signMessage",
  ];
  // v2.0.4: Set membership via captured Set.prototype.has, immune to Array.prototype.includes overrides.
  const SOLANA_INSPECT_SET = new NativeSet(SOLANA_INSPECT_METHODS);

  // B1 fix: Synchronous document_start per-frame secret CustomEvent handshake (zero window.postMessage).
  const HS_ATTR = "data-ccat-hs";
  function randomHex(byteCount = 16) {
    const arr = new NativeUint8Array(byteCount);
    nativeGetRandomValues(arr);
    let out = "";
    for (let i = 0; i < arr.length; i++) {
      const hex = call(nativeNumberToString, arr[i], 16);
      out += call(nativeStringPadStart, hex, 2, "0");
    }
    return out;
  }

  let channel = null;
  try {
    const root = document.documentElement;
    if (root) {
      const existing = root.getAttribute(HS_ATTR);
      if (existing) {
        root.removeAttribute(HS_ATTR);
        const parsed = nativeJsonParse(existing);
        if (parsed && parsed.reqEvent && parsed.resEvent && parsed.token) {
          channel = parsed;
        }
      }
      if (!channel) {
        channel = nativeObjectCreate(null);
        channel.reqEvent = "__ccat_req_" + randomHex(16);
        channel.resEvent = "__ccat_res_" + randomHex(16);
        channel.token = randomHex(24);
        root.setAttribute(HS_ATTR, safeJsonStringify(channel));
      }
    }
  } catch {
    channel = null;
  }

  const pending = new NativeMap();

  if (channel) {
    call(nativeAddEventListener, document, channel.resEvent, (ev) => {
      const rawDetail = readEventDetail(ev);
      if (typeof rawDetail !== "string") return;
      let d = null;
      try { d = nativeJsonParse(rawDetail); } catch { return; }
      if (!d || typeof d !== "object" || d.token !== channel.token || d.type !== "CCAT_PRESIGN_DECISION") return;
      const entry = call(nativeMapGet, pending, d.requestId);
      if (!entry) return;
      call(nativeMapDelete, pending, d.requestId);
      nativeClearTimeout(entry.timer);
      entry.resolve(d.decision === "allow" ? "allow" : "block");
    }, true);
  }

  function bytesToBase64(bytes) {
    let bin = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      const sub = call(nativeUint8Subarray, bytes, i, i + chunk);
      for (let j = 0; j < sub.length; j++) bin += nativeFromCharCode(sub[j]);
    }
    return nativeBtoa(bin);
  }

  // v2.0.6: shared snapshot / clone caps. safeClone caps >= snapshot caps, and exceeding any cap
  // fails closed ({ __ccat_unserializable: true }) instead of silently dropping entries.
  const MAX_SNAP_DEPTH = 24;
  const MAX_SNAP_ARRAY_LEN = 4096;
  const MAX_SNAP_KEYS = 512;

  function serializeSolanaTx(tx) {
    if (tx === null || tx === undefined) return null;
    if (typeof tx === "function") return makeUnserializableSentinel();
    if (typeof tx === "object" && hasOwnNative(tx, "__ccat_unserializable") && tx.__ccat_unserializable === true) {
      return makeUnserializableSentinel();
    }
    if (tx instanceof NativeUint8Array) return { __ccat_bytes_b64: bytesToBase64(tx) };
    if (tx instanceof NativeArrayBuffer) return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(tx)) };
    if (nativeArrayBufferIsView(tx)) {
      return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(tx.buffer, tx.byteOffset, tx.byteLength)) };
    }
    if (typeof tx === "object") {
      // v2.0.8: defense-in-depth fail-closed checks on nested callable structural fields.
      if (typeof tx.message === "function" || typeof tx.instructions === "function") {
        return makeUnserializableSentinel();
      }
      // v2.0.7: collect ALL present representations (never early-return on a short/dummy serialize()
      // and never ignore serializeMessage() or tx.message.serialize()). Fail closed if none yield data.
      const res = nativeObjectCreate(null);
      let hasAny = false;

      if (typeof tx.serialize === "function") {
        try {
          const b = tx.serialize({ requireAllSignatures: false, verifySignatures: false });
          const u8 = toUint8ArraySafe(b);
          if (u8) {
            nativeDefineProperty(res, "__ccat_bytes_b64", makeDataDescriptor(bytesToBase64(u8), true, true, true));
            hasAny = true;
          }
        } catch { /* fall through to other representations */ }
      }

      if (typeof tx.serializeMessage === "function") {
        try {
          const mb = tx.serializeMessage();
          const mu8 = toUint8ArraySafe(mb);
          if (mu8) {
            nativeDefineProperty(res, "__ccat_msg_bytes_b64", makeDataDescriptor(bytesToBase64(mu8), true, true, true));
            hasAny = true;
          }
        } catch { /* fall through */ }
      }

      if (tx.message && typeof tx.message === "object" && typeof tx.message.serialize === "function") {
        try {
          const imb = tx.message.serialize();
          const imu8 = toUint8ArraySafe(imb);
          if (imu8) {
            nativeDefineProperty(res, "__ccat_message_serialize_b64", makeDataDescriptor(bytesToBase64(imu8), true, true, true));
            hasAny = true;
          }
        } catch { /* fall through */ }
      }

      if (nativeArrayIsArray(tx.instructions)) {
        const outIxs = [];
        for (let i = 0; i < tx.instructions.length; i++) {
          const ix = tx.instructions[i];
          if (typeof ix === "function") return makeUnserializableSentinel();
          if (!ix || typeof ix !== "object") continue;
          if (typeof ix.programId === "function" || typeof ix.data === "function" || typeof ix.keys === "function") {
            return makeUnserializableSentinel();
          }
          const outKeys = [];
          if (nativeArrayIsArray(ix.keys)) {
            for (let j = 0; j < ix.keys.length; j++) {
              const k = ix.keys[j];
              if (typeof k === "function") return makeUnserializableSentinel();
              if (typeof k === "string") {
                pushArrayElem(outKeys, k);
              } else {
                const pk = k && k.pubkey;
                if (typeof pk === "function") return makeUnserializableSentinel();
                pushArrayElem(outKeys, typeof pk === "string"
                  ? pk
                  : (pk && typeof pk.toBase58 === "function" ? pk.toBase58() : ""));
              }
            }
          }
          const pidStr = typeof ix.programId === "string"
            ? ix.programId
            : (ix.programId && typeof ix.programId.toBase58 === "function" ? ix.programId.toBase58() : NativeString(ix.programId || ""));
          if (!pidStr) return makeUnserializableSentinel();
          const ixDataBytes = ix.data ? toUint8ArraySafe(ix.data) : null;
          pushArrayElem(outIxs, {
            programId: pidStr,
            keys: outKeys,
            data: ixDataBytes
              ? { __ccat_bytes_b64: bytesToBase64(ixDataBytes) }
              : { __ccat_bytes_b64: "" },
          });
        }
        nativeDefineProperty(res, "instructions", makeDataDescriptor(outIxs, true, true, true));
        hasAny = true;
      }

      if (tx.message && typeof tx.message === "object") {
        if (typeof tx.message.staticAccountKeys === "function" ||
            typeof tx.message.compiledInstructions === "function" ||
            typeof tx.message.addressTableLookups === "function") {
          return makeUnserializableSentinel();
        }
        if (nativeArrayIsArray(tx.message.staticAccountKeys)) {
          for (let i = 0; i < tx.message.staticAccountKeys.length; i++) {
            if (typeof tx.message.staticAccountKeys[i] === "function") return makeUnserializableSentinel();
          }
        }
        if (nativeArrayIsArray(tx.message.compiledInstructions)) {
          for (let i = 0; i < tx.message.compiledInstructions.length; i++) {
            const ci = tx.message.compiledInstructions[i];
            if (typeof ci === "function" || (ci && typeof ci === "object" && (
              typeof ci.data === "function" ||
              typeof ci.programIdIndex === "function" ||
              typeof ci.accountKeyIndexes === "function"
            ))) {
              return makeUnserializableSentinel();
            }
          }
        }
        if (nativeArrayIsArray(tx.message.addressTableLookups)) {
          for (let i = 0; i < tx.message.addressTableLookups.length; i++) {
            if (typeof tx.message.addressTableLookups[i] === "function") return makeUnserializableSentinel();
          }
        }
      }

      if (tx.message && nativeArrayIsArray(tx.message.compiledInstructions) && nativeArrayIsArray(tx.message.staticAccountKeys)) {
        const staticKeys = [];
        for (let i = 0; i < tx.message.staticAccountKeys.length; i++) {
          const k = tx.message.staticAccountKeys[i];
          pushArrayElem(staticKeys, typeof k === "string"
            ? k
            : (k && typeof k.toBase58 === "function" ? k.toBase58() : NativeString(k)));
        }
        const alts = [];
        if (nativeArrayIsArray(tx.message.addressTableLookups)) {
          for (let i = 0; i < tx.message.addressTableLookups.length; i++) pushArrayElem(alts, nativeObjectCreate(null));
        }
        const compiled = [];
        for (let i = 0; i < tx.message.compiledInstructions.length; i++) {
          const ci = tx.message.compiledInstructions[i];
          const ciDataBytes = ci.data ? toUint8ArraySafe(ci.data) : null;
          pushArrayElem(compiled, {
            programIdIndex: ci.programIdIndex,
            data: ciDataBytes
              ? { __ccat_bytes_b64: bytesToBase64(ciDataBytes) }
              : { __ccat_bytes_b64: "" },
          });
        }
        nativeDefineProperty(res, "message", makeDataDescriptor({
          staticAccountKeys: staticKeys,
          addressTableLookups: alts,
          compiledInstructions: compiled,
        }, true, true, true));
        hasAny = true;
      }

      return hasAny ? res : makeUnserializableSentinel();
    }
    return makeUnserializableSentinel();
  }

  // C4 / v2.0.6 fix: Safe clone handling BigInt, TypedArrays, circular refs; caps match snapshot caps
  // and fail closed (throw -> { __ccat_unserializable: true }) when exceeded instead of truncating.
  function safeClone(val, seen = new NativeWeakSet(), depth = 0) {
    if (val === null || val === undefined) return val;
    const t = typeof val;
    if (t === "boolean" || t === "number" || t === "string") return val;
    if (t === "bigint") return nativeBigIntToString ? call(nativeBigIntToString, val) : NativeString(val);
    if (t === "function" || t === "symbol") throw new NativeError("CCAT_CLONE_FN");
    if (depth > MAX_SNAP_DEPTH) throw new NativeError("CCAT_CLONE_DEPTH");
    if (val instanceof NativeUint8Array) return { __ccat_bytes_b64: bytesToBase64(val) };
    if (val instanceof NativeArrayBuffer) return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(val)) };
    if (nativeArrayBufferIsView(val)) {
      return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(val.buffer, val.byteOffset, val.byteLength)) };
    }
    if (call(nativeWeakSetHas, seen, val)) return "[Circular]";
    call(nativeWeakSetAdd, seen, val);
    if (nativeArrayIsArray(val)) {
      if (val.length > MAX_SNAP_ARRAY_LEN) throw new NativeError("CCAT_CLONE_ARRAY_LEN");
      const out = [];
      for (let i = 0; i < val.length; i++) setArrayElem(out, i, safeClone(val[i], seen, depth + 1));
      return out;
    }
    const out = nativeObjectCreate(null);
    const keys = nativeKeys(val);
    if (keys.length > MAX_SNAP_KEYS) throw new NativeError("CCAT_CLONE_KEYS");
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      const v = safeClone(val[k], seen, depth + 1);
      if (v !== undefined) nativeDefineProperty(out, k, makeDataDescriptor(v, true, true, true));
    }
    return out;
  }

  function sanitizeParams(chain, method, params) {
    try {
      if (params && typeof params === "object" && hasOwnNative(params, "__ccat_unserializable") && params.__ccat_unserializable === true) {
        return makeUnserializableSentinel();
      }
      if (chain === "solana") {
        if (method === "signAllTransactions") {
          // v2.0.9 HIGH #2: fail closed on any non-array input (e.g. non-array iterables).
          if (!nativeArrayIsArray(params)) return makeUnserializableSentinel();
          if (params.length > MAX_SNAP_ARRAY_LEN) return makeUnserializableSentinel();
          const out = [];
          for (let i = 0; i < params.length; i++) {
            const item = serializeSolanaTx(params[i]);
            if (item && typeof item === "object" && hasOwnNative(item, "__ccat_unserializable") && item.__ccat_unserializable === true) {
              return makeUnserializableSentinel();
            }
            pushArrayElem(out, item);
          }
          return out;
        }
        if (method === "signTransaction" || method === "signAndSendTransaction") {
          return serializeSolanaTx(params);
        }
        if (method === "signMessage") {
          const msg = (params && typeof params === "object" && !(params instanceof NativeUint8Array) && !(params instanceof NativeArrayBuffer) && !nativeArrayBufferIsView(params) && params.message !== undefined)
            ? params.message
            : params;
          if (msg instanceof NativeUint8Array) return { __ccat_bytes_b64: bytesToBase64(msg) };
          if (msg instanceof NativeArrayBuffer) return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(msg)) };
          if (nativeArrayBufferIsView(msg)) {
            return { __ccat_bytes_b64: bytesToBase64(new NativeUint8Array(msg.buffer, msg.byteOffset, msg.byteLength)) };
          }
          if (typeof msg === "string") return msg;
          return safeClone(msg);
        }
      }
      return safeClone(params);
    } catch {
      return makeUnserializableSentinel();
    }
  }

  // v2.0.4: pure callback-based firewall check (no async/await, no Promise.prototype.then/constructor
  // on the decision path, and safeJsonStringify so Object.prototype.toJSON cannot leak or rewrite).
  function requestFirewallCheckCb(chain, method, params, onDecision) {
    if (!channel) {
      // Fail-closed if handshake channel is unavailable
      onDecision("block");
      return;
    }
    // Unpredictable requestId from bound native crypto (page-hooked randomUUID cannot predict it)
    const requestId = nativeRandomUUID ? nativeRandomUUID() : randomHex(16);
    const timer = nativeSetTimeout(() => {
      if (call(nativeMapHas, pending, requestId)) {
        call(nativeMapDelete, pending, requestId);
        onDecision("block");
      }
    }, 120000);
    const entry = nativeObjectCreate(null);
    entry.resolve = onDecision;
    entry.timer = timer;
    call(nativeMapSet, pending, requestId, entry);
    try {
      const payloadObj = nativeObjectCreate(null);
      payloadObj.token = channel.token;
      payloadObj.type = "CCAT_PRESIGN_INSPECT";
      payloadObj.requestId = requestId;
      payloadObj.chain = chain;
      payloadObj.method = method;
      payloadObj.origin = window.location ? window.location.origin : "";
      payloadObj.params = sanitizeParams(chain, method, params);
      const payload = safeJsonStringify(payloadObj);
      call(nativeDispatchEvent, document, new NativeCustomEvent(channel.reqEvent, makeEventInit(payload)));
    } catch {
      // Fail-closed (Medium #6): never allow if dispatch fails
      nativeClearTimeout(timer);
      call(nativeMapDelete, pending, requestId);
      onDecision("block");
    }
  }

  function makeBlockedError() {
    const err = new NativeError("Blocked by Costco Cat Pre-Sign Firewall (User Cancelled).");
    err.code = 4001; // EIP-1193 User Rejected Request
    return err;
  }

  function lockMethod(target, prop, wrappedFn) {
    try {
      const desc = nativeGetOwnPropertyDescriptor(target, prop);
      if (desc && desc.configurable === false) {
        if (desc.writable) {
          target[prop] = wrappedFn;
          return true;
        }
        return false;
      }
      // v2.0.4: null-prototype descriptor so page-defined Object.prototype.get/set cannot break defineProperty.
      nativeDefineProperty(target, prop, makeDataDescriptor(wrappedFn, false, false, true));
      return true;
    } catch {
      try {
        target[prop] = wrappedFn;
        return true;
      } catch {
        return false;
      }
    }
  }

  // v2.0.5/v2.0.6: single-read deep snapshots hardened against Array.prototype[0] setters,
  // Object.prototype inherited leaks, serialize/serializeMessage/toBase58 TOCTOU, prototype getters,
  // and truncation mismatches (fail closed on cap exceeded or snapshot error).
  function hasOwnNative(obj, key) {
    try { return nativeReflectGetOwnPropertyDescriptor(obj, key) !== undefined; } catch { return false; }
  }
  function hasPropInChain(obj, key) {
    let cur = obj;
    for (let hop = 0; hop < 32 && cur !== null && cur !== undefined; hop++) {
      try {
        if (nativeReflectGetOwnPropertyDescriptor(cur, key) !== undefined) return true;
        cur = nativeGetPrototypeOf(cur);
      } catch { return false; }
    }
    return false;
  }
  function isAccessorDescriptor(d) {
    return d !== undefined && d !== null && (typeof d.get === "function" || typeof d.set === "function");
  }
  // Read one property exactly once with ordinary [[Get]] semantics (what the wallet itself would read).
  function readPropOnce(obj, key) {
    try { return nativeReflectGet(obj, key, obj); } catch { return undefined; }
  }
  function copyBytesOnce(view) {
    const len = view.byteLength;
    const src = new NativeUint8Array(view.buffer, view.byteOffset, len);
    const out = new NativeUint8Array(len);
    for (let i = 0; i < len; i++) out[i] = src[i];
    return out;
  }
  function toUint8ArraySafe(b) {
    if (!b || typeof b !== "object") return null;
    try {
      if (b instanceof NativeUint8Array) return copyBytesOnce(b);
      if (b instanceof NativeArrayBuffer) return copyBytesOnce(new NativeUint8Array(b));
      if (nativeArrayBufferIsView(b)) return copyBytesOnce(b);
      if (nativeArrayIsArray(b)) {
        const len = b.length;
        if (typeof len !== "number" || len < 0 || len > 1048576) return null;
        const u8 = new NativeUint8Array(len);
        for (let i = 0; i < len; i++) u8[i] = b[i] & 0xff;
        return u8;
      }
    } catch { return null; }
    return null;
  }
  // EVM snapshot: null-prototype objects, defineProperty arrays, fail-closed on functions/symbols or cap exceeded.
  function snapshotEvmValue(val, seen, depth) {
    if (val === null || val === undefined) return val;
    const t = typeof val;
    if (t === "function" || t === "symbol") throw new NativeError("CCAT_EVM_FN");
    if (t !== "object") return val;
    if (depth > MAX_SNAP_DEPTH) throw new NativeError("CCAT_SNAP_DEPTH");
    try {
      if (val instanceof NativeUint8Array || nativeArrayBufferIsView(val)) return copyBytesOnce(val);
      if (val instanceof NativeArrayBuffer) return copyBytesOnce(new NativeUint8Array(val));
    } catch { /* fall through */ }
    const prior = call(nativeMapGet, seen, val);
    if (prior !== undefined) return prior;
    let isArr = false;
    try { isArr = nativeArrayIsArray(val); } catch { isArr = false; }
    if (isArr) {
      const out = [];
      call(nativeMapSet, seen, val, out);
      let len = 0;
      try { len = readPropOnce(val, "length"); } catch { len = 0; }
      if (typeof len === "number" && len > MAX_SNAP_ARRAY_LEN) throw new NativeError("CCAT_SNAP_ARRAY_LEN");
      len = typeof len === "number" && len > 0 ? len : 0;
      for (let i = 0; i < len; i++) {
        setArrayElem(out, i, snapshotEvmValue(readPropOnce(val, NativeString(i)), seen, depth + 1));
      }
      return out;
    }
    // v2.0.6: null-prototype object so inherited Object.prototype.* properties (e.g. .data) can never leak.
    const out = nativeObjectCreate(null);
    call(nativeMapSet, seen, val, out);
    let keys;
    try { keys = nativeReflectOwnKeys(val); } catch { keys = []; }
    if (keys.length > MAX_SNAP_KEYS) throw new NativeError("CCAT_SNAP_KEYS");
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      if (typeof k !== "string") continue;
      const v = snapshotEvmValue(readPropOnce(val, k), seen, depth + 1);
      if (v === undefined) continue;
      try { nativeDefineProperty(out, k, makeDataDescriptor(v, true, true, true)); } catch { /* ignore */ }
    }
    return out;
  }
  // Snapshot an EVM JSON-RPC request object ({ method, params, id, jsonrpc }) with null prototype.
  function snapshotEvmRequest(args) {
    if (!args || (typeof args !== "object" && typeof args !== "function")) return args;
    const seen = new NativeMap();
    const out = nativeObjectCreate(null);
    call(nativeMapSet, seen, args, out);
    let keys;
    try { keys = nativeReflectOwnKeys(args); } catch { keys = []; }
    let capExceeded = false;
    if (keys.length > MAX_SNAP_KEYS) {
      capExceeded = true;
      try { nativeDefineProperty(out, "method", makeDataDescriptor(readPropOnce(args, "method"), true, true, true)); } catch { /* ignore */ }
      try { nativeDefineProperty(out, "params", makeDataDescriptor(makeUnserializableSentinel(), true, true, true)); } catch { /* ignore */ }
    } else {
      for (let i = 0; i < keys.length; i++) {
        const k = keys[i];
        if (typeof k !== "string") continue;
        let v;
        if (k === "method") {
          v = readPropOnce(args, k);
        } else {
          try {
            v = snapshotEvmValue(readPropOnce(args, k), seen, 1);
          } catch {
            capExceeded = true;
            v = makeUnserializableSentinel();
          }
        }
        try { nativeDefineProperty(out, k, makeDataDescriptor(v, true, true, true)); } catch { /* ignore */ }
      }
      // method / params inherited from a prototype (or a prototype getter) are read once too.
      if (!hasOwnNative(out, "method")) {
        try { nativeDefineProperty(out, "method", makeDataDescriptor(readPropOnce(args, "method"), true, true, true)); } catch { /* ignore */ }
      }
      if (!hasOwnNative(out, "params")) {
        const p = readPropOnce(args, "params");
        if (p !== undefined) {
          let sp;
          try {
            sp = snapshotEvmValue(p, seen, 1);
          } catch {
            capExceeded = true;
            sp = makeUnserializableSentinel();
          }
          try { nativeDefineProperty(out, "params", makeDataDescriptor(sp, true, true, true)); } catch { /* ignore */ }
        }
      }
      if (capExceeded) {
        try { nativeDefineProperty(out, "params", makeDataDescriptor(makeUnserializableSentinel(), true, true, true)); } catch { /* ignore */ }
      }
    }
    if (out.method !== undefined && out.method !== null && typeof out.method !== "string") {
      try { nativeDefineProperty(out, "method", makeDataDescriptor(NativeString(out.method), true, true, true)); } catch {
        try { nativeDefineProperty(out, "method", makeDataDescriptor("", true, true, true)); } catch { /* ignore */ }
      }
    }
    return out;
  }
  function evmMethodOf(snap) {
    return snap && typeof snap === "object" && typeof snap.method === "string" ? snap.method : "";
  }
  function snapshotEvmParams(params) {
    try {
      return snapshotEvmValue(params, new NativeMap(), 0);
    } catch {
      return makeUnserializableSentinel();
    }
  }

  // v2.0.6: Solana structural properties that must be read once and pinned as own data properties
  // even when inherited from a prototype chain (defeats prototype getter TOCTOU).
  const SOL_STRUCT_KEYS = [
    "instructions", "message", "compiledInstructions",
    "staticAccountKeys", "addressTableLookups",
    "programId", "pubkey", "keys", "data",
    "accountKeyIndexes", "programIdIndex"
  ];
  // v2.0.8: fail closed on any nested callable function in Solana structural fields or arrays;
  // only known method keys are handled by the pinning logic below.
  const SOL_STRUCT_SET = new NativeSet(SOL_STRUCT_KEYS);
  const SOL_ALLOWED_METHOD_KEYS = new NativeSet([
    "serialize", "serializeMessage", "toBase58", "toString", "valueOf"
  ]);

  function pinSolBytesMethod(out, val, propName, fn, callArgsArr) {
    if (typeof fn !== "function") return;
    let bytes = null;
    try {
      const b = nativeReflectApply(fn, val, callArgsArr);
      bytes = toUint8ArraySafe(b);
    } catch { bytes = null; }
    if (bytes) {
      const pinned = function ccatPinnedBytes() { return copyBytesOnce(bytes); };
      try { nativeDefineProperty(out, propName, makeDataDescriptor(pinned, true, true, false)); } catch { /* ignore */ }
    } else {
      // v2.0.6: throw-pin on throw/null/invalid return so wallet can NEVER invoke live attacker method later.
      const pinnedThrow = function ccatPinnedThrow() {
        throw new NativeError("Costco Cat Pre-Sign Firewall: pinned " + propName + "() failed during inspection");
      };
      try { nativeDefineProperty(out, propName, makeDataDescriptor(pinnedThrow, true, true, false)); } catch { /* ignore */ }
    }
  }

  // v2.0.9 HIGH #1: Unspoofable internal-slot checks for built-in JS collection/intrinsic instances.
  // Plain objects with Symbol.toStringTag = "Map" or Proxies throw TypeError here and return false.
  function isNativeMap(val) {
    try { call(nativeMapHas, val, undefined); return true; } catch { return false; }
  }
  function isNativeSet(val) {
    try { call(nativeSetHas, val, undefined); return true; } catch { return false; }
  }
  function isNativeWeakMap(val) {
    try { call(nativeWeakMapHas, val, ObjectPrototype); return true; } catch { return false; }
  }
  function isNativeWeakSet(val) {
    try { call(nativeWeakSetHas, val, ObjectPrototype); return true; } catch { return false; }
  }
  function isNativeDate(val) {
    try { call(nativeDateGetTime, val); return true; } catch { return false; }
  }
  function isNativeRegExp(val) {
    try {
      if (nativeRegExpSourceGet) { call(nativeRegExpSourceGet, val); return true; }
      return false;
    } catch { return false; }
  }

  // v2.0.9 HIGH #2: Pin a non-writable, non-configurable own [Symbol.iterator] on snapshotted arrays
  // backed by null-prototype iterator & result objects over the captured elements, immune to
  // Array.prototype[Symbol.iterator], Object.prototype[Symbol.iterator], and %ArrayIteratorPrototype%.next pollution.
  function pinSafeArrayIterator(arr, elems) {
    if (!nativeSymbolIterator) return;
    const len = elems.length;
    const safeIterFn = function ccatSafeArrayIterator() {
      let idx = 0;
      const iter = nativeObjectCreate(null);
      const nextFn = function next() {
        const res = nativeObjectCreate(null);
        if (idx < len) {
          res.value = elems[idx++];
          res.done = false;
        } else {
          res.value = undefined;
          res.done = true;
        }
        return res;
      };
      nativeDefineProperty(iter, "next", makeDataDescriptor(nextFn, false, false, false));
      nativeDefineProperty(iter, nativeSymbolIterator, makeDataDescriptor(function selfIter() { return iter; }, false, false, false));
      return iter;
    };
    try {
      nativeDefineProperty(arr, nativeSymbolIterator, makeDataDescriptor(safeIterFn, false, false, false));
    } catch { /* ignore */ }
  }

  // Solana snapshot: wallet-compatible shapes, single-read, pinned serialize/serializeMessage/toBase58,
  // own-pinned inherited structural props, defineProperty arrays with pinned safe iterator,
  // unspoofable built-in collection cloning (Map/Set/WeakMap/WeakSet/Date/RegExp), fail-closed on cap/error.
  function snapshotSolanaValue(val, seen, depth) {
    if (val === null || val === undefined) return val;
    const t = typeof val;
    if (t !== "object" && t !== "function") return val;
    if (t === "function") throw new NativeError("CCAT_SOL_FN");
    if (depth > MAX_SNAP_DEPTH) throw new NativeError("CCAT_SOL_DEPTH");
    try {
      if (val instanceof NativeUint8Array) return copyBytesOnce(val);
      if (val instanceof NativeArrayBuffer) return copyBytesOnce(new NativeUint8Array(val));
      if (nativeArrayBufferIsView(val)) return copyBytesOnce(val);
    } catch { /* fall through */ }
    const prior = call(nativeMapGet, seen, val);
    if (prior !== undefined) return prior;
    let isArr = false;
    try { isArr = nativeArrayIsArray(val); } catch { isArr = false; }
    if (isArr) {
      const out = [];
      const elems = [];
      call(nativeMapSet, seen, val, out);
      let len = readPropOnce(val, "length");
      if (typeof len === "number" && len > MAX_SNAP_ARRAY_LEN) throw new NativeError("CCAT_SOL_ARRAY_LEN");
      len = typeof len === "number" && len > 0 ? len : 0;
      for (let i = 0; i < len; i++) {
        const el = readPropOnce(val, NativeString(i));
        if (typeof el === "function") throw new NativeError("CCAT_SOL_FN");
        const snappedEl = snapshotSolanaValue(el, seen, depth + 1);
        setArrayElem(out, i, snappedEl);
        setArrayElem(elems, i, snappedEl);
      }
      pinSafeArrayIterator(out, elems);
      return out;
    }
    // v2.0.9 HIGH #1: Clone genuine built-in collection/intrinsic instances (verified via internal slots)
    // so e.g. @solana/web3.js Message.indexToProgramIds (a Map whose Map.prototype.keys is a function)
    // does not trip SOL_STRUCT_KEYS, while still failing closed if any attacker own properties are attached.
    if (isNativeMap(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      const outMap = new NativeMap();
      call(nativeMapSet, seen, val, outMap);
      let count = 0;
      call(nativeMapForEach, val, (mv, mk) => {
        if (++count > MAX_SNAP_KEYS) throw new NativeError("CCAT_SOL_KEYS");
        const smk = snapshotSolanaValue(mk, seen, depth + 1);
        const smv = snapshotSolanaValue(mv, seen, depth + 1);
        call(nativeMapSet, outMap, smk, smv);
      });
      return outMap;
    }
    if (isNativeSet(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      const outSet = new NativeSet();
      call(nativeMapSet, seen, val, outSet);
      let count = 0;
      call(nativeSetForEach, val, (sv) => {
        if (++count > MAX_SNAP_KEYS) throw new NativeError("CCAT_SOL_KEYS");
        call(nativeSetAdd, outSet, snapshotSolanaValue(sv, seen, depth + 1));
      });
      return outSet;
    }
    if (isNativeWeakMap(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      const outWm = new NativeWeakMap();
      call(nativeMapSet, seen, val, outWm);
      return outWm;
    }
    if (isNativeWeakSet(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      const outWs = new NativeWeakSet();
      call(nativeMapSet, seen, val, outWs);
      return outWs;
    }
    if (isNativeDate(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      return new NativeDate(call(nativeDateGetTime, val));
    }
    if (isNativeRegExp(val)) {
      let ownK;
      try { ownK = nativeReflectOwnKeys(val); } catch { ownK = []; }
      if (ownK.length > 0) throw new NativeError("CCAT_SOL_BUILTIN_OWN");
      const src = call(nativeRegExpSourceGet, val);
      const flg = nativeRegExpFlagsGet ? call(nativeRegExpFlagsGet, val) : "";
      return new NativeRegExp(src, flg);
    }
    let proto = null;
    try { proto = nativeGetPrototypeOf(val); } catch { proto = null; }
    const out = nativeObjectCreate(proto);
    call(nativeMapSet, seen, val, out);
    let serializeFn = null;
    let serializeSeen = false;
    let serializeMsgFn = null;
    let serializeMsgSeen = false;
    let toBase58Fn = null;
    let toBase58Seen = false;
    let toStringFn = null;
    let toStringSeen = false;
    let keys;
    try { keys = nativeReflectOwnKeys(val); } catch { keys = []; }
    if (keys.length > MAX_SNAP_KEYS) throw new NativeError("CCAT_SOL_KEYS");
    for (let i = 0; i < keys.length; i++) {
      const k = keys[i];
      if (k === nativeSymbolToPrimitive) continue;
      let d;
      try { d = nativeReflectGetOwnPropertyDescriptor(val, k); } catch { d = undefined; }
      const v = readPropOnce(val, k);
      if (k === "serialize") {
        serializeFn = typeof v === "function" ? v : null;
        serializeSeen = true;
      } else if (k === "serializeMessage") {
        serializeMsgFn = typeof v === "function" ? v : null;
        serializeMsgSeen = true;
      } else if (k === "toBase58") {
        toBase58Fn = typeof v === "function" ? v : null;
        toBase58Seen = true;
      } else if (k === "toString") {
        toStringFn = typeof v === "function" ? v : null;
        toStringSeen = true;
      }
      if (typeof v === "function") {
        if (call(nativeSetHas, SOL_STRUCT_SET, k) || !call(nativeSetHas, SOL_ALLOWED_METHOD_KEYS, k)) {
          throw new NativeError("CCAT_SOL_FN");
        }
      }
      const skipRecurse = call(nativeSetHas, SOL_ALLOWED_METHOD_KEYS, k);
      const sv = skipRecurse ? v : snapshotSolanaValue(v, seen, depth + 1);
      const isAcc = isAccessorDescriptor(d);
      try {
        nativeDefineProperty(out, k, makeDataDescriptor(sv, d === undefined || d.writable !== false || isAcc, true, d !== undefined && d.enumerable === true));
      } catch { /* ignore */ }
    }
    // Pin inherited Solana structural properties once as own data properties (defeats proto getters & Proxy traps).
    for (let i = 0; i < SOL_STRUCT_KEYS.length; i++) {
      const sk = SOL_STRUCT_KEYS[i];
      if (!hasOwnNative(out, sk)) {
        const sv = readPropOnce(val, sk);
        if (typeof sv === "function") throw new NativeError("CCAT_SOL_FN");
        if (sv !== undefined || hasPropInChain(val, sk)) {
          const snapped = sv === undefined ? undefined : snapshotSolanaValue(sv, seen, depth + 1);
          try { nativeDefineProperty(out, sk, makeDataDescriptor(snapped, true, true, true)); } catch { /* ignore */ }
        }
      }
    }
    // Pin serialize() and serializeMessage(): single call, throw-pinned if call throws or returns non-bytes.
    let ser = serializeFn;
    if (!serializeSeen) {
      try { ser = readPropOnce(val, "serialize"); } catch { ser = null; }
    }
    pinSolBytesMethod(out, val, "serialize", ser, [{ requireAllSignatures: false, verifySignatures: false }]);

    let serMsg = serializeMsgFn;
    if (!serializeMsgSeen) {
      try { serMsg = readPropOnce(val, "serializeMessage"); } catch { serMsg = null; }
    }
    pinSolBytesMethod(out, val, "serializeMessage", serMsg, []);

    // Pin toBase58(): single call, replaced with () => pinnedStr (or throw-pinned on failure).
    let tb58 = toBase58Fn;
    if (!toBase58Seen) {
      try { tb58 = readPropOnce(val, "toBase58"); } catch { tb58 = null; }
    }
    let b58Pinned = null;
    let b58Ok = false;
    if (typeof tb58 === "function") {
      try {
        const res = nativeReflectApply(tb58, val, []);
        if (typeof res === "string") {
          b58Pinned = res;
          b58Ok = true;
        }
      } catch { b58Ok = false; }
      if (b58Ok) {
        const pinnedB58 = function toBase58() { return b58Pinned; };
        try { nativeDefineProperty(out, "toBase58", makeDataDescriptor(pinnedB58, true, true, false)); } catch { /* ignore */ }
      } else {
        const pinnedB58Throw = function toBase58() {
          throw new NativeError("Costco Cat Pre-Sign Firewall: pinned toBase58() failed during inspection");
        };
        try { nativeDefineProperty(out, "toBase58", makeDataDescriptor(pinnedB58Throw, true, true, false)); } catch { /* ignore */ }
      }
    }
    // v2.0.7: pin toString() and neutralize valueOf / [Symbol.toPrimitive] so stateful coercion
    // cannot mutate programId / staticAccountKeys between inspection and signing.
    if (b58Ok) {
      const pinnedToStr = function toString() { return b58Pinned; };
      try { nativeDefineProperty(out, "toString", makeDataDescriptor(pinnedToStr, true, true, false)); } catch { /* ignore */ }
    } else {
      let tsFn = toStringFn;
      if (!toStringSeen) {
        try { tsFn = readPropOnce(val, "toString"); } catch { tsFn = null; }
      }
      if (typeof tsFn === "function" && tsFn !== nativeObjectToString) {
        let pinnedTs = null;
        let tsOk = false;
        try {
          const s = nativeReflectApply(tsFn, val, []);
          if (typeof s === "string") {
            pinnedTs = s;
            tsOk = true;
          }
        } catch { tsOk = false; }
        if (tsOk) {
          const pinnedToStr = function toString() { return pinnedTs; };
          try { nativeDefineProperty(out, "toString", makeDataDescriptor(pinnedToStr, true, true, false)); } catch { /* ignore */ }
        } else {
          const pinnedToStrThrow = function toString() {
            throw new NativeError("Costco Cat Pre-Sign Firewall: pinned toString() failed during inspection");
          };
          try { nativeDefineProperty(out, "toString", makeDataDescriptor(pinnedToStrThrow, true, true, false)); } catch { /* ignore */ }
        }
      } else {
        const safeDefaultToStr = function toString() { return "[object Object]"; };
        try { nativeDefineProperty(out, "toString", makeDataDescriptor(safeDefaultToStr, true, true, false)); } catch { /* ignore */ }
      }
    }
    const safeValueOf = function valueOf() { return out; };
    try { nativeDefineProperty(out, "valueOf", makeDataDescriptor(safeValueOf, true, true, false)); } catch { /* ignore */ }
    if (nativeSymbolToPrimitive) {
      try { nativeDefineProperty(out, nativeSymbolToPrimitive, makeDataDescriptor(undefined, true, true, false)); } catch { /* ignore */ }
    }
    return out;
  }
  function snapshotSolanaInput(val) {
    // v2.0.7: fail closed on callable function payloads and snapshot errors.
    if (typeof val === "function") return makeUnserializableSentinel();
    try { return snapshotSolanaValue(val, new NativeMap(), 0); } catch { return makeUnserializableSentinel(); }
  }
  // v2.0.9 HIGH #2: signAllTransactions must fail closed on non-array inputs (including non-array
  // iterables with inherited Symbol.iterator) and forward a fresh native array with a pinned safe iterator.
  function isArrayIteratorTampered() {
    try {
      if (nativeArrayIterator && ArrayPrototype[nativeSymbolIterator] !== nativeArrayIterator) return true;
      if (nativeArrayIterProto && nativeArrayIterNext && nativeArrayIterProto.next !== nativeArrayIterNext) return true;
    } catch { return true; }
    return false;
  }
  function snapshotSolanaTxList(val) {
    if (typeof val === "function") return makeUnserializableSentinel();
    if (isArrayIteratorTampered()) return makeUnserializableSentinel();
    let isArr = false;
    try { isArr = nativeArrayIsArray(val); } catch { isArr = false; }
    if (!isArr) return makeUnserializableSentinel();
    try {
      const len = readPropOnce(val, "length");
      if (typeof len !== "number" || !nativeNumberIsFinite(len) || len < 0 || len > MAX_SNAP_ARRAY_LEN || (len | 0) !== len) {
        return makeUnserializableSentinel();
      }
      const out = [];
      const elems = [];
      for (let i = 0; i < len; i++) {
        const el = readPropOnce(val, NativeString(i));
        if (typeof el === "function") return makeUnserializableSentinel();
        const snapped = snapshotSolanaInput(el);
        if (snapped && typeof snapped === "object" && hasOwnNative(snapped, "__ccat_unserializable") && snapped.__ccat_unserializable === true) {
          return makeUnserializableSentinel();
        }
        setArrayElem(out, i, snapped);
        setArrayElem(elems, i, snapped);
      }
      pinSafeArrayIterator(out, elems);
      return out;
    } catch {
      return makeUnserializableSentinel();
    }
  }
  // Wallet Standard input: { transaction | message, account, chain, ... } or raw bytes.
  function snapshotWsInput(inp) {
    if (typeof inp === "function") return makeUnserializableSentinel();
    if (!inp || typeof inp !== "object") return inp;
    try {
      if (inp instanceof NativeUint8Array || inp instanceof NativeArrayBuffer || nativeArrayBufferIsView(inp) || nativeArrayIsArray(inp)) {
        return snapshotSolanaInput(inp);
      }
      const out = nativeObjectCreate(null);
      let keys;
      try { keys = nativeReflectOwnKeys(inp); } catch { keys = []; }
      if (keys.length > MAX_SNAP_KEYS) return makeUnserializableSentinel();
      for (let i = 0; i < keys.length; i++) {
        const k = keys[i];
        const v = readPropOnce(inp, k);
        const sv = (k === "transaction" || k === "message") ? snapshotSolanaInput(v) : v;
        try { nativeDefineProperty(out, k, makeDataDescriptor(sv, true, true, true)); } catch { /* ignore */ }
      }
      if (!hasOwnNative(out, "transaction")) {
        const v = readPropOnce(inp, "transaction");
        if (v !== undefined) { try { nativeDefineProperty(out, "transaction", makeDataDescriptor(snapshotSolanaInput(v), true, true, true)); } catch { /* ignore */ } }
      }
      if (!hasOwnNative(out, "message")) {
        const v = readPropOnce(inp, "message");
        if (v !== undefined) { try { nativeDefineProperty(out, "message", makeDataDescriptor(snapshotSolanaInput(v), true, true, true)); } catch { /* ignore */ } }
      }
      return out;
    } catch {
      return makeUnserializableSentinel();
    }
  }
  // v2.0.7: inspect strictly by fnKey (signMessage -> snap.message only; signTransaction/signAndSendTransaction
  // -> snap.transaction only), failing closed if missing or callable so a decoy property cannot bypass inspection.
  function wsInspectPayload(snap, fnKey) {
    if (typeof snap === "function") return makeUnserializableSentinel();
    if (snap instanceof NativeUint8Array) return snap;
    if (snap && typeof snap === "object") {
      if (hasOwnNative(snap, "__ccat_unserializable") && snap.__ccat_unserializable === true) return snap;
      if (fnKey === "signMessage") {
        if (snap.message !== undefined && snap.message !== null) return snap.message;
        return makeUnserializableSentinel();
      }
      if (fnKey === "signTransaction" || fnKey === "signAndSendTransaction") {
        if (snap.transaction !== undefined && snap.transaction !== null) return snap.transaction;
        return makeUnserializableSentinel();
      }
    }
    return makeUnserializableSentinel();
  }

  // ---- EVM Provider Wrapper ----
  const wrappedEvmProviders = new NativeWeakSet();
  const wrappedEvmProtos = new NativeWeakSet();

  function makeWrappedEvmRequest(origFn) {
    const wrapped = function ccatWrappedRequest(args) {
      const self = this;
      const callArgs = copyArguments(arguments);
      // v2.0.5 N-A: snapshot once, inspect the snapshot, forward ONLY the snapshot (all paths).
      const snap = snapshotEvmRequest(args);
      if (callArgs.length > 0) setArrayElem(callArgs, 0, snap);
      const method = evmMethodOf(snap);
      if (call(nativeSetHas, EVM_INSPECT_METHODS, method)) {
        return new NativePromise((resolve, reject) => {
          requestFirewallCheckCb("evm", method, snap.params, (decision) => {
            if (decision !== "allow") {
              reject(makeBlockedError());
              return;
            }
            try {
              resolve(nativeReflectApply(origFn, self, callArgs));
            } catch (err) {
              reject(err);
            }
          });
        });
      }
      return nativeReflectApply(origFn, self, callArgs);
    };
    call(nativeWeakSetAdd, wrappedFns, wrapped);
    return wrapped;
  }

  function makeWrappedEvmSendAsync(origFn) {
    const wrapped = function ccatWrappedSendAsync(payload, cb) {
      const self = this;
      const callArgs = copyArguments(arguments);
      const snap = snapshotEvmRequest(payload);
      if (callArgs.length > 0) setArrayElem(callArgs, 0, snap);
      const method = evmMethodOf(snap);
      if (call(nativeSetHas, EVM_INSPECT_METHODS, method)) {
        requestFirewallCheckCb("evm", method, snap.params, (decision) => {
          if (decision !== "allow") {
            if (typeof cb === "function") cb(makeBlockedError(), null);
          } else {
            nativeReflectApply(origFn, self, callArgs);
          }
        });
        return;
      }
      return nativeReflectApply(origFn, self, callArgs);
    };
    call(nativeWeakSetAdd, wrappedFns, wrapped);
    return wrapped;
  }

  function makeWrappedEvmSend(origFn) {
    const wrapped = function ccatWrappedSend(payloadOrMethod, paramsOrCb) {
      const self = this;
      const callArgs = copyArguments(arguments);
      // Form 1: provider.send("eth_sign", [...]) -> Promise (method string is a primitive: read once by nature)
      if (typeof payloadOrMethod === "string") {
        const method = payloadOrMethod;
        const isInspected = call(nativeSetHas, EVM_INSPECT_METHODS, method);
        if (callArgs.length > 1 && paramsOrCb !== null && (typeof paramsOrCb === "object" || (isInspected && typeof paramsOrCb === "function"))) {
          setArrayElem(callArgs, 1, snapshotEvmParams(paramsOrCb));
        }
        if (isInspected) {
          const snapParams = callArgs.length > 1 ? callArgs[1] : undefined;
          return new NativePromise((resolve, reject) => {
            requestFirewallCheckCb("evm", method, snapParams, (decision) => {
              if (decision !== "allow") {
                reject(makeBlockedError());
                return;
              }
              try {
                resolve(nativeReflectApply(origFn, self, callArgs));
              } catch (err) {
                reject(err);
              }
            });
          });
        }
        return nativeReflectApply(origFn, self, callArgs);
      }
      // Form 2: provider.send({ method, params }, cb) or Promise (also accepts callable function payloads)
      if (payloadOrMethod && (typeof payloadOrMethod === "object" || typeof payloadOrMethod === "function")) {
        const snap = snapshotEvmRequest(payloadOrMethod);
        if (callArgs.length > 0) setArrayElem(callArgs, 0, snap);
        const method = evmMethodOf(snap);
        if (method && call(nativeSetHas, EVM_INSPECT_METHODS, method)) {
          if (typeof paramsOrCb === "function") {
            requestFirewallCheckCb("evm", method, snap.params, (decision) => {
              if (decision !== "allow") {
                paramsOrCb(makeBlockedError(), null);
              } else {
                nativeReflectApply(origFn, self, callArgs);
              }
            });
            return;
          }
          return new NativePromise((resolve, reject) => {
            requestFirewallCheckCb("evm", method, snap.params, (decision) => {
              if (decision !== "allow") {
                reject(makeBlockedError());
                return;
              }
              try {
                resolve(nativeReflectApply(origFn, self, callArgs));
              } catch (err) {
                reject(err);
              }
            });
          });
        }
      }
      return nativeReflectApply(origFn, self, callArgs);
    };
    call(nativeWeakSetAdd, wrappedFns, wrapped);
    return wrapped;
  }

  function isWrappedFn(fn) {
    return typeof fn === "function" && call(nativeWeakSetHas, wrappedFns, fn);
  }

  function wrapEvmPrototype(proto) {
    if (!proto || proto === ObjectPrototype || proto === FunctionPrototype) return;
    if (call(nativeWeakSetHas, wrappedEvmProtos, proto)) return;
    call(nativeWeakSetAdd, wrappedEvmProtos, proto);
    if (typeof proto.request === "function" && !isWrappedFn(proto.request)) lockMethod(proto, "request", makeWrappedEvmRequest(proto.request));
    if (typeof proto.sendAsync === "function" && !isWrappedFn(proto.sendAsync)) lockMethod(proto, "sendAsync", makeWrappedEvmSendAsync(proto.sendAsync));
    if (typeof proto.send === "function" && !isWrappedFn(proto.send)) lockMethod(proto, "send", makeWrappedEvmSend(proto.send));
  }

  function createEvmProxy(provider) {
    const cache = new NativeMap();
    const proxy = new NativeProxy({}, {
      get(_shadow, prop) {
        const val = nativeReflectGet(provider, prop, provider);
        if (prop === "request" && typeof val === "function") {
          if (isWrappedFn(val)) return val;
          let w = call(nativeMapGet, cache, "request");
          if (!w) { w = makeWrappedEvmRequest(bind(val, provider)); call(nativeMapSet, cache, "request", w); }
          return w;
        }
        if (prop === "sendAsync" && typeof val === "function") {
          if (isWrappedFn(val)) return val;
          let w = call(nativeMapGet, cache, "sendAsync");
          if (!w) { w = makeWrappedEvmSendAsync(bind(val, provider)); call(nativeMapSet, cache, "sendAsync", w); }
          return w;
        }
        if (prop === "send" && typeof val === "function") {
          if (isWrappedFn(val)) return val;
          let w = call(nativeMapGet, cache, "send");
          if (!w) { w = makeWrappedEvmSend(bind(val, provider)); call(nativeMapSet, cache, "send", w); }
          return w;
        }
        if (prop === "providers" && nativeArrayIsArray(val)) {
          const out = [];
          for (let i = 0; i < val.length; i++) pushArrayElem(out, wrapEvmProvider(val[i]));
          return out;
        }
        return typeof val === "function" ? bind(val, provider) : val;
      },
      has(_shadow, prop) { return prop in provider; },
      ownKeys() { return nativeReflectOwnKeys(provider); },
      getOwnPropertyDescriptor(_shadow, prop) {
        const d = nativeReflectGetOwnPropertyDescriptor(provider, prop);
        return d ? cloneConfigurableDescriptor(d) : undefined;
      },
    });
    call(nativeWeakSetAdd, wrappedEvmProviders, proxy);
    return proxy;
  }

  function wrapEvmProvider(provider) {
    if (!provider || (typeof provider !== "object" && typeof provider !== "function")) return provider;
    if (call(nativeWeakSetHas, wrappedEvmProviders, provider)) return provider;
    call(nativeWeakSetAdd, wrappedEvmProviders, provider);

    // Wrap multi-wallet providers array (e.g. window.ethereum.providers)
    try {
      if (nativeArrayIsArray(provider.providers)) {
        for (let i = 0; i < provider.providers.length; i++) {
          const wrappedSub = wrapEvmProvider(provider.providers[i]);
          if (wrappedSub !== provider.providers[i]) {
            try { provider.providers[i] = wrappedSub; } catch { /* ignore */ }
          }
        }
      }
    } catch { /* ignore */ }

    // B5 fix: also wrap & lock methods on the provider's prototype so p.request = Object.getPrototypeOf(p).request cannot bypass
    // v2.0.4: walk the whole prototype chain so Base.prototype.request cannot be used to bypass a subclass.
    try {
      let proto = nativeGetPrototypeOf(provider);
      for (let depth = 0; proto && proto !== ObjectPrototype && proto !== FunctionPrototype && depth < 32; depth++) {
        wrapEvmPrototype(proto);
        proto = nativeGetPrototypeOf(proto);
      }
    } catch { /* ignore */ }

    if (nativeIsFrozen(provider)) {
      return createEvmProxy(provider);
    }

    let ok = true;
    if (typeof provider.request === "function" && !isWrappedFn(provider.request)) {
      if (!lockMethod(provider, "request", makeWrappedEvmRequest(bind(provider.request, provider)))) ok = false;
    }
    if (typeof provider.sendAsync === "function" && !isWrappedFn(provider.sendAsync)) {
      if (!lockMethod(provider, "sendAsync", makeWrappedEvmSendAsync(bind(provider.sendAsync, provider)))) ok = false;
    }
    if (typeof provider.send === "function" && !isWrappedFn(provider.send)) {
      if (!lockMethod(provider, "send", makeWrappedEvmSend(bind(provider.send, provider)))) ok = false;
    }
    return ok ? provider : createEvmProxy(provider);
  }

  // Intercept window.ethereum assignment
  let currentEth = window.ethereum;
  if (currentEth) currentEth = wrapEvmProvider(currentEth);
  try {
    nativeDefineProperty(window, "ethereum", makeAccessorDescriptor(
      () => currentEth,
      (val) => { currentEth = wrapEvmProvider(val); },
      true,
      true
    ));
  } catch { /* window.ethereum already non-configurable */ }

  // Intercept EIP-6963 announced EVM providers (including frozen providers)
  const redispatched6963 = new NativeWeakSet();
  call(nativeAddEventListener, window, "eip6963:announceProvider", (ev) => {
    const detail6963 = readEventDetail(ev);
    if (!detail6963 || !detail6963.provider) return;
    if (call(nativeWeakSetHas, redispatched6963, detail6963)) return;
    const orig = detail6963.provider;
    const wrapped = wrapEvmProvider(orig);
    if (wrapped !== orig) {
      call(nativeStopImmediatePropagation, ev);
      const newDetail = nativeObjectFreeze({ info: detail6963.info, provider: wrapped });
      call(nativeWeakSetAdd, redispatched6963, newDetail);
      call(nativeDispatchEvent, window, new NativeCustomEvent("eip6963:announceProvider", makeEventInit(newDetail)));
    }
  }, true);

  // ---- Solana Provider Wrapper ----
  const wrappedSolProviders = new NativeWeakSet();
  const wrappedSolProtos = new NativeWeakSet();

  function makeWrappedSolMethod(method, origFn) {
    const wrapped = function ccatWrappedSolMethod() {
      const self = this;
      const callArgs = copyArguments(arguments);
      // v2.0.5 N-A / v2.0.9 HIGH #2: snapshot the Solana input once; for signAllTransactions, fail closed
      // on non-arrays and forward a fresh native array with a pinned safe [Symbol.iterator].
      if (method === "signAllTransactions") {
        setArrayElem(callArgs, 0, callArgs.length > 0 ? snapshotSolanaTxList(callArgs[0]) : makeUnserializableSentinel());
      } else if (callArgs.length > 0) {
        setArrayElem(callArgs, 0, snapshotSolanaInput(callArgs[0]));
      }
      const payload = callArgs[0];
      return new NativePromise((resolve, reject) => {
        requestFirewallCheckCb("solana", method, payload, (decision) => {
          if (decision !== "allow") {
            reject(makeBlockedError());
            return;
          }
          try {
            resolve(nativeReflectApply(origFn, self, callArgs));
          } catch (err) {
            reject(err);
          }
        });
      });
    };
    call(nativeWeakSetAdd, wrappedFns, wrapped);
    return wrapped;
  }

  function wrapSolPrototype(proto) {
    if (!proto || proto === ObjectPrototype || proto === FunctionPrototype) return;
    if (call(nativeWeakSetHas, wrappedSolProtos, proto)) return;
    call(nativeWeakSetAdd, wrappedSolProtos, proto);
    for (let i = 0; i < SOLANA_INSPECT_METHODS.length; i++) {
      const method = SOLANA_INSPECT_METHODS[i];
      if (typeof proto[method] === "function" && !isWrappedFn(proto[method])) {
        lockMethod(proto, method, makeWrappedSolMethod(method, proto[method]));
      }
    }
  }

  function createSolProxy(provider) {
    const cache = new NativeMap();
    const proxy = new NativeProxy({}, {
      get(_shadow, prop) {
        const val = nativeReflectGet(provider, prop, provider);
        const propStr = typeof prop === "symbol" ? "" : NativeString(prop);
        if (typeof val === "function" && propStr && call(nativeSetHas, SOLANA_INSPECT_SET, propStr)) {
          if (isWrappedFn(val)) return val;
          let w = call(nativeMapGet, cache, propStr);
          if (!w) { w = makeWrappedSolMethod(propStr, bind(val, provider)); call(nativeMapSet, cache, propStr, w); }
          return w;
        }
        return typeof val === "function" ? bind(val, provider) : val;
      },
      has(_shadow, prop) { return prop in provider; },
      ownKeys() { return nativeReflectOwnKeys(provider); },
      getOwnPropertyDescriptor(_shadow, prop) {
        const d = nativeReflectGetOwnPropertyDescriptor(provider, prop);
        return d ? cloneConfigurableDescriptor(d) : undefined;
      },
    });
    call(nativeWeakSetAdd, wrappedSolProviders, proxy);
    return proxy;
  }

  function wrapSolanaProvider(provider) {
    if (!provider || (typeof provider !== "object" && typeof provider !== "function")) return provider;
    if (call(nativeWeakSetHas, wrappedSolProviders, provider)) return provider;
    call(nativeWeakSetAdd, wrappedSolProviders, provider);

    // v2.0.4: walk the whole prototype chain so a base-class prototype method cannot bypass the wrapper.
    try {
      let proto = nativeGetPrototypeOf(provider);
      for (let depth = 0; proto && proto !== ObjectPrototype && proto !== FunctionPrototype && depth < 32; depth++) {
        wrapSolPrototype(proto);
        proto = nativeGetPrototypeOf(proto);
      }
    } catch { /* ignore */ }

    if (nativeIsFrozen(provider)) {
      return createSolProxy(provider);
    }

    let ok = true;
    for (let i = 0; i < SOLANA_INSPECT_METHODS.length; i++) {
      const method = SOLANA_INSPECT_METHODS[i];
      if (typeof provider[method] === "function" && !isWrappedFn(provider[method])) {
        if (!lockMethod(provider, method, makeWrappedSolMethod(method, bind(provider[method], provider)))) ok = false;
      }
    }
    return ok ? provider : createSolProxy(provider);
  }

  let currentSol = window.solana;
  if (currentSol) currentSol = wrapSolanaProvider(currentSol);
  try {
    nativeDefineProperty(window, "solana", makeAccessorDescriptor(
      () => currentSol,
      (val) => { currentSol = wrapSolanaProvider(val); },
      true,
      true
    ));
  } catch { /* ignore */ }

  // Wrap window.solflare (C4 #6)
  let currentSolflare = window.solflare;
  if (currentSolflare) currentSolflare = wrapSolanaProvider(currentSolflare);
  try {
    nativeDefineProperty(window, "solflare", makeAccessorDescriptor(
      () => currentSolflare,
      (val) => { currentSolflare = wrapSolanaProvider(val); },
      true,
      true
    ));
  } catch { /* ignore */ }

  // Wrap window.phantom (both phantom.solana AND phantom.ethereum, including late assignment after phantom = {})
  const hookedPhantomObjs = new NativeWeakSet();
  function hookPhantomContainer(obj) {
    if (!obj || typeof obj !== "object" || call(nativeWeakSetHas, hookedPhantomObjs, obj)) return obj;
    call(nativeWeakSetAdd, hookedPhantomObjs, obj);
    let pSol = obj.solana ? wrapSolanaProvider(obj.solana) : obj.solana;
    let pEth = obj.ethereum ? wrapEvmProvider(obj.ethereum) : obj.ethereum;
    try {
      nativeDefineProperty(obj, "solana", makeAccessorDescriptor(
        () => pSol,
        (v) => { pSol = wrapSolanaProvider(v); },
        true,
        true
      ));
    } catch { /* ignore */ }
    try {
      nativeDefineProperty(obj, "ethereum", makeAccessorDescriptor(
        () => pEth,
        (v) => { pEth = wrapEvmProvider(v); },
        true,
        true
      ));
    } catch { /* ignore */ }
    return obj;
  }

  let currentPhantom = window.phantom;
  if (currentPhantom) hookPhantomContainer(currentPhantom);
  try {
    nativeDefineProperty(window, "phantom", makeAccessorDescriptor(
      () => currentPhantom,
      (val) => { currentPhantom = hookPhantomContainer(val); },
      true,
      true
    ));
  } catch { /* ignore */ }

  // Wallet Standard registration event hook (C4 #4 & #5: WeakSet guard, variadic inputs[0..N], frozen feature proxy)
  const wrappedWsFeatures = new NativeWeakSet();
  const WS_SOL_FEATURES = ["solana:signTransaction", "solana:signAndSendTransaction", "solana:signMessage"];

  function wrapWsFeature(feat, fnKey) {
    if (!feat || typeof feat !== "object" || call(nativeWeakSetHas, wrappedWsFeatures, feat)) return feat;
    call(nativeWeakSetAdd, wrappedWsFeatures, feat);
    if (typeof feat[fnKey] !== "function") return feat;

    const orig = bind(feat[fnKey], feat);
    const wrapped = function ccatWrappedWS() {
      const rawInputs = copyArguments(arguments);
      // v2.0.5 N-A: snapshot every variadic input once; inspect and forward ONLY the snapshots.
      const inputs = [];
      for (let i = 0; i < rawInputs.length; i++) setArrayElem(inputs, i, snapshotWsInput(rawInputs[i]));
      // Inspect ALL variadic inputs (not just inputs[0]) via callback chain (no async/await or spread)
      return new NativePromise((resolve, reject) => {
        let idx = 0;
        function checkNext() {
          if (idx >= inputs.length) {
            try {
              resolve(nativeReflectApply(orig, undefined, inputs));
            } catch (err) {
              reject(err);
            }
            return;
          }
          const inp = inputs[idx++];
          const txPayload = wsInspectPayload(inp, fnKey);
          requestFirewallCheckCb("solana", fnKey, txPayload, (decision) => {
            if (decision !== "allow") {
              reject(makeBlockedError());
              return;
            }
            checkNext();
          });
        }
        checkNext();
      });
    };
    call(nativeWeakSetAdd, wrappedFns, wrapped);

    if (isWrappedFn(feat[fnKey])) return feat;
    if (!nativeIsFrozen(feat) && lockMethod(feat, fnKey, wrapped)) {
      return feat;
    }
    const proxy = new NativeProxy({}, {
      get(_shadow, prop) {
        if (prop === fnKey) return wrapped;
        const v = nativeReflectGet(feat, prop, feat);
        return typeof v === "function" ? bind(v, feat) : v;
      },
      has(_shadow, prop) { return prop in feat; },
      ownKeys() { return nativeReflectOwnKeys(feat); },
      getOwnPropertyDescriptor(_shadow, prop) {
        const d = nativeReflectGetOwnPropertyDescriptor(feat, prop);
        return d ? cloneConfigurableDescriptor(d) : undefined;
      },
    });
    call(nativeWeakSetAdd, wrappedWsFeatures, proxy);
    return proxy;
  }

  call(nativeAddEventListener, window, "wallet-standard:register-wallet", (ev) => {
    try {
      const regFn = ev && readEventDetail(ev);
      if (typeof regFn === "function") {
        regFn({
          register() {
            for (let wi = 0; wi < arguments.length; wi++) {
              const w = arguments[wi];
              if (!w || !w.features) continue;
              for (let fi = 0; fi < WS_SOL_FEATURES.length; fi++) {
                const featName = WS_SOL_FEATURES[fi];
                const feat = w.features[featName];
                if (feat && typeof feat === "object") {
                  const fnKey = call(nativeStringSplit, featName, ":")[1];
                  const wrappedFeat = wrapWsFeature(feat, fnKey);
                  if (wrappedFeat !== feat) {
                    try { w.features[featName] = wrappedFeat; } catch { /* ignore */ }
                  }
                }
              }
            }
          },
        });
      }
    } catch { /* ignore */ }
  }, true);
})();
