import Foundation
import Security

/// Keeps the keys to someone's server
enum Keychain {
    /// The one that Apple Health's data is sent with
    static var key: String? {
        get { read("Apple Health key") }
        set { write(newValue, as: "Apple Health key") }
    }

    /// The website's sign-in, as JSON. See SignIn.
    static var signIn: String? {
        get { read("Sign-in") }
        set { write(newValue, as: "Sign-in") }
    }

    private static func item(_ name: String) -> [CFString: Any] {
        [kSecClass: kSecClassGenericPassword, kSecAttrService: "Smidgen", kSecAttrAccount: name]
    }

    private static func read(_ name: String) -> String? {
        var found: CFTypeRef?
        let query = item(name).merging([kSecReturnData: true, kSecMatchLimit: kSecMatchLimitOne]) { $1 }
        guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess, let data = found as? Data else { return nil }
        return String(decoding: data, as: UTF8.self)
    }

    private static func write(_ value: String?, as name: String) {
        SecItemDelete(item(name) as CFDictionary)
        guard let value else { return }
        let new = item(name).merging([
            kSecValueData: Data(value.utf8),
            // Syncing and Siri also work while the phone is locked, but not before it's been unlocked once
            kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]) { $1 }
        SecItemAdd(new as CFDictionary, nil)
    }
}
