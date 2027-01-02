const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const ALPHABET_MAP = {};
for (let i = 0; i < ALPHABET.length; i += 1) {
    ALPHABET_MAP[ALPHABET[i]] = i;
}
export function decodeBase58(input) {
    const text = input.trim();
    if (!text)
        return null;
    let zeros = 0;
    while (zeros < text.length && text[zeros] === "1")
        zeros += 1;
    const bytes = [];
    for (let i = zeros; i < text.length; i += 1) {
        const value = ALPHABET_MAP[text[i]];
        if (value === undefined)
            return null;
        let carry = value;
        for (let j = 0; j < bytes.length; j += 1) {
            carry += bytes[j] * 58;
            bytes[j] = carry & 0xff;
            carry >>= 8;
        }
        while (carry > 0) {
            bytes.push(carry & 0xff);
            carry >>= 8;
        }
    }
    const decoded = new Uint8Array(zeros + bytes.length);
    for (let i = 0; i < bytes.length; i += 1) {
        decoded[decoded.length - 1 - i] = bytes[i];
    }
    return decoded;
}
export function encodeBase58(bytes) {
    let zeros = 0;
    while (zeros < bytes.length && bytes[zeros] === 0)
        zeros += 1;
    const digits = [];
    for (let i = zeros; i < bytes.length; i += 1) {
        let carry = bytes[i];
        for (let j = 0; j < digits.length; j += 1) {
            carry += digits[j] << 8;
            digits[j] = carry % 58;
            carry = (carry / 58) | 0;
        }
        while (carry > 0) {
            digits.push(carry % 58);
            carry = (carry / 58) | 0;
        }
    }
    let out = "1".repeat(zeros);
    for (let i = digits.length - 1; i >= 0; i -= 1) {
        out += ALPHABET[digits[i]];
    }
    return out;
}
