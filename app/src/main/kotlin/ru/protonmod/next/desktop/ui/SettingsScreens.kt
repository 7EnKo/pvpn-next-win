package ru.protonmod.next.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ru.protonmod.next.desktop.core.AppVersion
import ru.protonmod.next.desktop.core.STRATEGIES

@Composable
private fun ToggleRow(title: String, subtitle: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (subtitle.isNotBlank()) Text(subtitle, style = MaterialTheme.typography.bodyMedium)
        }
        Switch(
            checked = checked,
            onCheckedChange = onChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = Color.White,
                checkedTrackColor = ProtonPalette.CornflowerBlue,
                uncheckedThumbColor = ProtonPalette.Dolphin,
                uncheckedTrackColor = ProtonPalette.Bastille,
            ),
        )
    }
}

@Composable
fun SettingsContent(state: AppState) {
    val s = state.core.settings
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("Настройки") { state.go("home") }

        SectionTitle("Подключение")
        SettingsRow(
            "Раздельное туннелирование",
            if (s.splitTunnelEnabled || s.ruDirect) "Включено" else "Выключено",
        ) { state.go("split") }
        SettingsRow("Обход блокировки API", s.strategy) { state.go("api") }
        SettingsRow("AmneziaWG (обфускация)", if (s.useAwg) s.awg else "Выключено") { state.go("awg") }
        SettingsRow("DNS", s.dns) { state.go("dns") }

        SectionTitle("Сертификат")
        SettingsRow("Управление сертификатом", if (s.extendedCert) "Расширенный (1 год)" else "Короткий") { state.go("cert") }

        SectionTitle("Аккаунт")
        SettingsRow("Обновить список серверов", "Запросить у Proton") {
            state.run {
                if (!state.core.loggedIn) {
                    state.log("Гостевой вход…")
                    state.core.guestLogin { m -> state.log(m) }
                    state.loggedIn = true
                }
                state.servers = state.core.fetchServers { m -> state.log(m) }
                state.log("Готово: ${state.servers.size} серверов")
            }
        }
        SettingsRow("Выйти", if (state.core.loggedIn) "Сессия активна" else "Нет сессии") {
            state.run {
                state.core.logout()
                state.loggedIn = false
                state.servers = emptyList()
                state.connected = false
            }
        }

        SectionTitle("О приложении")
        SettingsRow("Версия ${AppVersion.VERSION}", AppVersion.REPO) { state.go("about") }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
fun SplitContent(state: AppState) {
    val s = state.core.settings
    var newIp by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("Раздельное туннелирование") { state.back() }
        Text(
            "Трафик к указанным адресам идёт мимо VPN, остальной — через туннель.",
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
        )
        ToggleRow("Включить", "Список исключений", s.splitTunnelEnabled) { v ->
            state.core.updateSettings { it.copy(splitTunnelEnabled = v) }
            state.tick++
        }
        DividerLine()
        ToggleRow("Российские адреса напрямую", "Список RIR (~8700 префиксов)", s.ruDirect) { v ->
            state.core.updateSettings { it.copy(ruDirect = v) }
            state.tick++
        }
        DividerLine()
        ToggleRow("Локальная сеть мимо VPN", "LAN 192.168.x.x / 10.x.x.x", s.allowLan) { v ->
            state.core.updateSettings { it.copy(allowLan = v) }
            state.tick++
        }
        DividerLine()
        ToggleRow("Не рвать SSH-сессии", "Авто-исключение портов ${s.sshPorts.joinToString(", ")}", s.keepSsh) { v ->
            state.core.updateSettings { it.copy(keepSsh = v) }
            state.tick++
        }
        DividerLine()
        SectionTitle("Исключённые адреса")
        s.excludedIps.forEach { ip ->
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(ip, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
                TextButton(onClick = {
                    state.core.updateSettings { it.copy(excludedIps = it.excludedIps - ip) }
                    state.tick++
                }) { Text("Удалить", color = ProtonPalette.Mauvelous) }
            }
        }
        if (s.excludedIps.isEmpty()) {
            Text("Список пуст", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(horizontal = 16.dp))
        }
        Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = newIp,
                onValueChange = { newIp = it },
                placeholder = { Text("IP или CIDR", color = ProtonPalette.Dolphin) },
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = ProtonPalette.CornflowerBlue,
                    unfocusedBorderColor = ProtonPalette.GunPowder,
                    focusedTextColor = Color.White,
                    unfocusedTextColor = Color.White,
                ),
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(8.dp))
            TextButton(onClick = {
                val v = newIp.trim()
                if (v.isNotEmpty()) {
                    state.core.updateSettings { it.copy(splitTunnelEnabled = true, excludedIps = it.excludedIps + v) }
                    newIp = ""
                    state.tick++
                }
            }) { Text("Добавить", color = ProtonPalette.Portage) }
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
fun ApiContent(state: AppState) {
    val s = state.core.settings
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("Обход блокировки API") { state.back() }
        Text(
            "Стратегия обращения к API Proton. auto перебирает direct → Cloudflare → Deno.",
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
        )
        STRATEGIES.forEach { strategy ->
            Row(
                Modifier.fillMaxWidth().clickable {
                    state.core.updateSettings { it.copy(strategy = strategy) }
                    state.tick++
                }.padding(horizontal = 16.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    if (strategy == s.strategy) "●  $strategy" else "○  $strategy",
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (strategy == s.strategy) ProtonPalette.Portage else Color.White,
                    modifier = Modifier.weight(1f),
                )
            }
            DividerLine()
        }
        if (s.strategy == "custom_proxy") {
            var host by remember { mutableStateOf(s.proxyHost) }
            var port by remember { mutableStateOf(s.proxyPort.toString()) }
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = host, onValueChange = { host = it },
                    placeholder = { Text("Host", color = ProtonPalette.Dolphin) },
                    singleLine = true, modifier = Modifier.weight(1f),
                    colors = OutlinedTextFieldDefaults.colors(focusedTextColor = Color.White, unfocusedTextColor = Color.White),
                )
                Spacer(Modifier.width(8.dp))
                OutlinedTextField(
                    value = port, onValueChange = { port = it },
                    placeholder = { Text("Port", color = ProtonPalette.Dolphin) },
                    singleLine = true, modifier = Modifier.width(96.dp),
                    colors = OutlinedTextFieldDefaults.colors(focusedTextColor = Color.White, unfocusedTextColor = Color.White),
                )
            }
            TextButton(onClick = {
                state.core.updateSettings { it.copy(proxyHost = host.trim(), proxyPort = port.toIntOrNull() ?: 1080) }
                state.tick++
            }, modifier = Modifier.padding(horizontal = 16.dp)) { Text("Сохранить", color = ProtonPalette.Portage) }
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
fun AwgContent(state: AppState) {
    val s = state.core.settings
    var params by remember { mutableStateOf(s.awg) }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("AmneziaWG") { state.back() }
        ToggleRow("Использовать обфускацию", "Jc/Jmin/Jmax/S1/S2/H1–H4", s.useAwg) { v ->
            state.core.updateSettings { it.copy(useAwg = v) }
            state.tick++
        }
        DividerLine()
        Text(
            "Параметры (например Jc=3,Jmin=1,Jmax=3)",
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
        )
        OutlinedTextField(
            value = params, onValueChange = { params = it },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = ProtonPalette.CornflowerBlue,
                unfocusedBorderColor = ProtonPalette.GunPowder,
                focusedTextColor = Color.White,
                unfocusedTextColor = Color.White,
            ),
        )
        TextButton(onClick = {
            state.core.updateSettings { it.copy(awg = params.trim()) }
            state.tick++
        }, modifier = Modifier.padding(horizontal = 16.dp)) { Text("Сохранить", color = ProtonPalette.Portage) }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
fun DnsContent(state: AppState) {
    val s = state.core.settings
    var dns by remember { mutableStateOf(s.dns) }
    Column(Modifier.fillMaxSize()) {
        ScreenHeader("DNS") { state.back() }
        Text("Адрес DNS-сервера в туннеле", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
        OutlinedTextField(
            value = dns, onValueChange = { dns = it },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = ProtonPalette.CornflowerBlue,
                unfocusedBorderColor = ProtonPalette.GunPowder,
                focusedTextColor = Color.White,
                unfocusedTextColor = Color.White,
            ),
        )
        TextButton(onClick = {
            state.core.updateSettings { it.copy(dns = dns.trim().ifBlank { "10.2.0.1" }) }
            state.tick++
        }, modifier = Modifier.padding(horizontal = 16.dp)) { Text("Сохранить", color = ProtonPalette.Portage) }
    }
}

@Composable
fun CertContent(state: AppState) {
    val s = state.core.settings
    val sess = state.core.session
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("Управление сертификатом") { state.back() }
        Card(
            colors = CardDefaults.cardColors(containerColor = ProtonPalette.BalticSea),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth().padding(16.dp),
        ) {
            Column(Modifier.padding(16.dp)) {
                Text("Сертификат WireGuard", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(6.dp))
                Text(
                    if (sess.wgCertificate.isBlank()) "Нет сертификата" else "Выдан",
                    style = MaterialTheme.typography.bodyMedium,
                )
                if (sess.certExpiresAt > 0) {
                    Text(
                        "Действует до: " + java.time.Instant.ofEpochSecond(sess.certExpiresAt)
                            .atZone(java.time.ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofPattern("dd.MM.yyyy HH:mm")),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
                if (sess.vpnIpv4.isNotBlank()) Text("IPv4: ${sess.vpnIpv4}", style = MaterialTheme.typography.bodyMedium)
            }
        }
        ToggleRow("Расширенный сертификат", "1 год, Mode=persistent", s.extendedCert) { v ->
            state.core.updateSettings { it.copy(extendedCert = v) }
            state.tick++
        }
        DividerLine()
        SettingsRow("Перевыпустить сертификат", "Новый ключ WireGuard") {
            state.run {
                state.log("Перевыпуск сертификата…")
                state.core.refreshCertificate()
                state.log("Сертификат обновлён")
                state.tick++
            }
        }
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
fun AboutContent(state: AppState) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        ScreenHeader("О приложении") { state.back() }
        Card(
            colors = CardDefaults.cardColors(containerColor = ProtonPalette.BalticSea),
            shape = RoundedCornerShape(16.dp),
            modifier = Modifier.fillMaxWidth().padding(16.dp),
        ) {
            Column(Modifier.padding(16.dp)) {
                Text("PVPN-Next для Windows", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(4.dp))
                Text("Версия ${AppVersion.VERSION}", style = MaterialTheme.typography.bodyMedium)
                Text(AppVersion.REPO_URL, style = MaterialTheme.typography.bodyMedium, color = ProtonPalette.Portage)
                Spacer(Modifier.height(8.dp))
                Text(
                    "Неофициальный порт Proton VPN-Next (Android, GPL-3.0). Не связан с Proton AG.",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
        if (state.log.isNotBlank()) {
            Text(state.log, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(horizontal = 16.dp))
        }
        Spacer(Modifier.height(24.dp))
    }
}
