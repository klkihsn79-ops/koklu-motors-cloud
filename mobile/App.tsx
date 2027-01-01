import React, { useEffect, useState } from "react";
import {
  ActivityIndicator, KeyboardAvoidingView, Platform, Pressable, SafeAreaView,
  ScrollView, StatusBar, StyleSheet, Text, TextInput, View,
} from "react-native";
import * as SecureStore from "expo-secure-store";
import { getDashboard, login, type DashboardResponse, type User } from "./src/api";
import { theme } from "./src/theme";

const TOKEN_KEY = "koklu_motors_access_token";
const money = (value: number) =>
  new Intl.NumberFormat("tr-TR", { style: "currency", currency: "TRY", maximumFractionDigits: 0 }).format(value || 0);

export default function App() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  const loadDashboard = async (accessToken: string) => {
    const result = await getDashboard(accessToken);
    setDashboard(result);
  };

  useEffect(() => {
    (async () => {
      try {
        const saved = await SecureStore.getItemAsync(TOKEN_KEY);
        if (saved) {
          setToken(saved);
          await loadDashboard(saved);
          const storedUser = await SecureStore.getItemAsync("koklu_motors_user");
          if (storedUser) setUser(JSON.parse(storedUser) as User);
        }
      } catch {
        await SecureStore.deleteItemAsync(TOKEN_KEY);
        await SecureStore.deleteItemAsync("koklu_motors_user");
        setToken(null);
      } finally {
        setBusy(false);
      }
    })();
  }, []);

  const handleLogin = async () => {
    setError("");
    if (!username.trim() || !password) {
      setError("Kullanıcı adı ve şifreyi girin.");
      return;
    }
    setBusy(true);
    try {
      const result = await login(username, password);
      await SecureStore.setItemAsync(TOKEN_KEY, result.token);
      await SecureStore.setItemAsync("koklu_motors_user", JSON.stringify(result.user));
      setToken(result.token);
      setUser(result.user);
      setPassword("");
      await loadDashboard(result.token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Giriş yapılamadı.");
    } finally {
      setBusy(false);
    }
  };

  const handleLogout = async () => {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
    await SecureStore.deleteItemAsync("koklu_motors_user");
    setToken(null);
    setUser(null);
    setDashboard(null);
    setPassword("");
    setError("");
  };

  const refresh = async () => {
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await loadDashboard(token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Bilgiler yenilenemedi.");
    } finally {
      setBusy(false);
    }
  };

  if (busy && !token) {
    return <SafeAreaView style={styles.center}><StatusBar barStyle="light-content" /><ActivityIndicator color={theme.colors.gold} size="large" /></SafeAreaView>;
  }

  if (!token) {
    return (
      <SafeAreaView style={styles.safe}>
        <StatusBar barStyle="light-content" />
        <KeyboardAvoidingView style={styles.loginWrap} behavior={Platform.OS === "ios" ? "padding" : undefined}>
          <View style={styles.brandMark}><Text style={styles.brandK}>K</Text></View>
          <Text style={styles.brand}>KÖKLÜ MOTORS</Text>
          <Text style={styles.brandSub}>GALERİ YÖNETİM SİSTEMİ</Text>
          <View style={styles.loginCard}>
            <Text style={styles.heading}>Hoş Geldiniz</Text>
            <Text style={styles.muted}>Hesabınızla güvenli giriş yapın.</Text>
            <Text style={styles.label}>Kullanıcı adı</Text>
            <TextInput value={username} onChangeText={setUsername} autoCapitalize="characters" autoCorrect={false} placeholder="Kullanıcı adınız" placeholderTextColor={theme.colors.muted} style={styles.input} />
            <Text style={styles.label}>Şifre</Text>
            <TextInput value={password} onChangeText={setPassword} secureTextEntry placeholder="Şifreniz" placeholderTextColor={theme.colors.muted} style={styles.input} onSubmitEditing={handleLogin} />
            {!!error && <Text style={styles.error}>{error}</Text>}
            <Pressable style={styles.primaryButton} onPress={handleLogin} disabled={busy}>
              {busy ? <ActivityIndicator color={theme.colors.background} /> : <Text style={styles.primaryText}>GİRİŞ YAP</Text>}
            </Pressable>
          </View>
          <Text style={styles.footer}>KALİTE · GÜVEN · MEMNUNİYET</Text>
        </KeyboardAvoidingView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar barStyle="light-content" />
      <ScrollView contentContainerStyle={styles.dashboardWrap}>
        <View style={styles.topbar}>
          <View><Text style={styles.brandSmall}>KÖKLÜ MOTORS</Text><Text style={styles.muted}>Bulut Yönetim</Text></View>
          <Pressable onPress={handleLogout} style={styles.logout}><Text style={styles.logoutText}>Çıkış</Text></Pressable>
        </View>
        <Text style={styles.dashboardTitle}>Genel Bakış</Text>
        <Text style={styles.greeting}>Hoş geldin, {user?.display_name || "Kullanıcı"}</Text>
        {!!error && <Text style={styles.error}>{error}</Text>}
        <View style={styles.statCard}><Text style={styles.statLabel}>Stoktaki araç</Text><Text style={styles.statValue}>{dashboard?.stock_count ?? "—"}</Text><Text style={styles.statHint}>Güncel stok adedi</Text></View>
        {user?.role === "manager" && <><View style={styles.statCard}><Text style={styles.statLabel}>Stok alış toplamı</Text><Text style={styles.statValue}>{dashboard ? money(dashboard.stock_purchase_total) : "—"}</Text></View>
        <View style={styles.statCard}><Text style={styles.statLabel}>Toplam masraf</Text><Text style={styles.statValue}>{dashboard ? money(dashboard.expense_total) : "—"}</Text></View></>}
        <Pressable style={styles.primaryButton} onPress={refresh} disabled={busy}>
          {busy ? <ActivityIndicator color={theme.colors.background} /> : <Text style={styles.primaryText}>Bilgileri Yenile</Text>}
        </Pressable>
        <View style={styles.note}><Text style={styles.noteTitle}>Mobil uygulama – ilk sürüm</Text><Text style={styles.noteText}>Güvenli giriş ve genel bakış bağlantısı hazır. Araç, muhasebe ve diğer modüller mevcut API yetkileri doğrulanarak sırayla eklenecek.</Text></View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: theme.colors.background },
  center: { flex: 1, alignItems: "center", justifyContent: "center", backgroundColor: theme.colors.background },
  loginWrap: { flex: 1, justifyContent: "center", paddingHorizontal: 24 },
  brandMark: { width: 62, height: 62, borderRadius: 18, borderWidth: 1, borderColor: theme.colors.gold, alignSelf: "center", alignItems: "center", justifyContent: "center", marginBottom: 14 },
  brandK: { color: theme.colors.gold, fontSize: 38, fontWeight: "300" },
  brand: { color: theme.colors.text, fontSize: 23, fontWeight: "800", letterSpacing: 3, textAlign: "center" },
  brandSub: { color: theme.colors.gold, fontSize: 10, letterSpacing: 2, textAlign: "center", marginTop: 8, marginBottom: 34 },
  loginCard: { backgroundColor: theme.colors.surface, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 20, padding: 22 },
  heading: { color: theme.colors.text, fontSize: 24, fontWeight: "700" },
  muted: { color: theme.colors.muted, fontSize: 13, marginTop: 5 },
  label: { color: theme.colors.text, fontSize: 13, fontWeight: "600", marginTop: 20, marginBottom: 8 },
  input: { backgroundColor: theme.colors.surfaceRaised, color: theme.colors.text, borderColor: theme.colors.border, borderWidth: 1, borderRadius: 11, paddingHorizontal: 14, paddingVertical: 13, fontSize: 15 },
  primaryButton: { backgroundColor: theme.colors.gold, borderRadius: 12, minHeight: 48, alignItems: "center", justifyContent: "center", paddingHorizontal: 18, marginTop: 22 },
  primaryText: { color: theme.colors.background, fontWeight: "800", letterSpacing: 1 },
  error: { color: theme.colors.danger, marginTop: 12, fontSize: 13 },
  footer: { color: theme.colors.muted, textAlign: "center", letterSpacing: 2, fontSize: 10, marginTop: 32 },
  dashboardWrap: { padding: 22, paddingBottom: 40 },
  topbar: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginBottom: 28 },
  brandSmall: { color: theme.colors.gold, fontSize: 16, fontWeight: "800", letterSpacing: 2 },
  logout: { borderWidth: 1, borderColor: theme.colors.border, borderRadius: 10, paddingHorizontal: 15, paddingVertical: 9 },
  logoutText: { color: theme.colors.text, fontWeight: "600" },
  dashboardTitle: { color: theme.colors.text, fontSize: 30, fontWeight: "800" },
  greeting: { color: theme.colors.muted, marginTop: 6, marginBottom: 22 },
  statCard: { backgroundColor: theme.colors.surface, borderWidth: 1, borderColor: theme.colors.border, borderRadius: 17, padding: 19, marginBottom: 13 },
  statLabel: { color: theme.colors.muted, fontSize: 13 },
  statValue: { color: theme.colors.goldLight, fontSize: 25, fontWeight: "800", marginTop: 8 },
  statHint: { color: theme.colors.muted, fontSize: 11, marginTop: 5 },
  note: { borderLeftWidth: 3, borderLeftColor: theme.colors.gold, backgroundColor: theme.colors.surface, padding: 15, borderRadius: 10, marginTop: 22 },
  noteTitle: { color: theme.colors.text, fontWeight: "700", marginBottom: 6 },
  noteText: { color: theme.colors.muted, lineHeight: 20, fontSize: 12 },
});
