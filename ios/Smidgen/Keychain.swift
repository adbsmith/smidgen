import Foundation
import Security

/// Keeps the key that Apple Health's data is sent with
enum Keychain {
    private static let item: [CFString: Any] = [
        kSecClass: kSecClassGenericPassword, kSecAttrService: "Smidgen", kSecAttrAccount: "Apple Health key",
    ]

    static var key: String? {
        get {
            var found: CFTypeRef?
            let query = item.merging([kSecReturnData: true, kSecMatchLimit: kSecMatchLimitOne]) { $1 }
            guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess, let data = found as? Data else { return nil }
            return String(decoding: data, as: UTF8.self)
        }
        set {
            SecItemDelete(item as CFDictionary)
            guard let newValue else { return }
            let new = item.merging([
                kSecValueData: Data(newValue.utf8),
                // Syncing also happens while the phone is locked, but not before it's been unlocked once
                kSecAttrAccessible: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
            ]) { $1 }
            SecItemAdd(new as CFDictionary, nil)
        }
    }
}
