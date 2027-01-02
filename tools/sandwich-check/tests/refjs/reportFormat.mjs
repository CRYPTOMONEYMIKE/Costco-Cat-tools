import { UNCHECKED_MESSAGE } from "./constants.mjs";
export function formatCheckRow(check) {
    if (check.slot == null)
        return check.message;
    const signature = check.victimSignature.length > 12
        ? `${check.victimSignature.slice(0, 4)}…${check.victimSignature.slice(-4)}`
        : check.victimSignature;
    const prefix = check.victimSignature ? `${signature} · ` : "";
    const detail = check.status === "unchecked" ? UNCHECKED_MESSAGE : check.message;
    return `${prefix}slot ${check.slot} · ${detail}`;
}
export function shouldLinkExplorer(source) {
    return source === "live";
}
