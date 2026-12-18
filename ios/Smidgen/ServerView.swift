import SwiftUI

/// Asks where the server is. Looks like the website's sign-in page, which comes next.
struct ServerView: View {
    @AppStorage("typed address") private var address = ""
    @State private var problem: String?
    @State private var isChecking = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                // As wide as the label, whatever the size of the phone
                Text("Smidgen")
                    .font(.system(size: 200, weight: .black))
                    .tracking(-4)
                    .minimumScaleFactor(0.1)
                    .lineLimit(1)
                    .frame(maxWidth: .infinity, maxHeight: 104)
                    .accessibilityAddTraits(.isHeader)
                Rule(height: 1)
                Text("This app shows your own Smidgen server.")
                    .padding(.vertical, 8)
                Rule(height: 9)

                Text("Server address").bold().padding(.top, 12)
                TextField("192.168.1.20:8082", text: $address)
                    .textContentType(.URL)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .submitLabel(.go)
                    .onSubmit(connect)
                    .accessibilityLabel("Server address")
                    .padding(.horizontal, 12)
                    .frame(height: 46)
                    .overlay(RoundedRectangle(cornerRadius: 3).stroke(.secondary))
                    .padding(.top, 4)
                if let problem {
                    Text(problem).bold().foregroundStyle(Color.over).padding(.top, 8)
                }
                Text("It’s what you type into a browser to open it. If your iPhone asks about devices on your local network, allow it: that’s how the app reaches a server at home.")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, 8)

                Button(action: connect) {
                    HStack {
                        if isChecking { ProgressView().tint(.onBerry) }
                        Text("Connect").bold()
                    }
                    .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.berry)
                .disabled(isChecking || address.isEmpty)
            }
            .padding(8)
            .overlay(Rectangle().stroke(Color.primary))
            .padding(.horizontal, 16)
            .padding(.top, 48)
            .frame(maxWidth: 400)
            .frame(maxWidth: .infinity)

            Link("No server yet? Here’s how to set one up.", destination: URL(string: "https://github.com/adbsmith/smidgen")!)
                .foregroundStyle(Color.berry)
                .font(.footnote)
                .padding()
        }
        .scrollBounceBehavior(.basedOnSize)
    }

    private func connect() {
        let candidates = Server.candidates(for: address)
        guard !candidates.isEmpty else {
            problem = "That isn’t an address. It looks like 192.168.1.20:8082, or https://food.example.com."
            return
        }
        problem = nil
        isChecking = true
        Task {
            defer { isChecking = false }
            var firstProblem: String?
            for candidate in candidates {
                do {
                    Settings.shared.server = try await candidate.check()
                    return
                } catch {
                    firstProblem = firstProblem ?? Problem.explain(error)
                }
            }
            problem = firstProblem
        }
    }
}

/// A black line across, as on a Nutrition Facts label
struct Rule: View {
    let height: CGFloat

    var body: some View {
        Rectangle().fill(height > 1 ? Color.primary : Color.secondary.opacity(0.5)).frame(height: height)
    }
}

/// A filled button in the website's color
struct BerryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .padding(.horizontal, 16)
            .foregroundStyle(Color.onBerry)
            .background(Color.berry, in: RoundedRectangle(cornerRadius: 3))
            .opacity(isEnabled ? (configuration.isPressed ? 0.7 : 1) : 0.5)
    }
}

extension ButtonStyle where Self == BerryButtonStyle {
    static var berry: BerryButtonStyle { BerryButtonStyle() }
}
