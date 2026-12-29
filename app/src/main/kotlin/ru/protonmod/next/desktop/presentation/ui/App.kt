package ru.protonmod.next.desktop.presentation.ui

import ru.protonmod.next.desktop.presentation.AppState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.PowerSettingsNew
import androidx.compose.material.icons.rounded.Public
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.pointerHoverIcon
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CropSquare
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.serialization.json.JsonObject
import java.util.Locale

fun countryName(cc: String): String {
    if (cc.isBlank()) return "Неизвестно"
    val name = Locale("", cc.uppercase()).getDisplayCountry(Locale("ru"))
    return name.ifBlank { cc.uppercase() }
}

@Composable
fun App(
    state: AppState,
    onMinimize: () -> Unit = {},
    onMaximize: () -> Unit = {},
    onClose: () -> Unit = {},
    onDragStart: () -> Unit = {},
    onDrag: () -> Unit = {},
    onDragEnd: () -> Unit = {},
) {
    ProtonNextTheme {
        Column(Modifier.fillMaxSize().background(ProtonPalette.Cinder)) {
            TitleBar(state, onMinimize, onMaximize, onClose, onDragStart, onDrag, onDragEnd)
            AppBody(state, Modifier.weight(1f))
        }
    }
}

@Composable
private fun AppBody(state: AppState, modifier: Modifier = Modifier) {
    Scaffold(
            modifier = modifier,
            containerColor = ProtonPalette.Cinder,
            bottomBar = { BottomNav(state) },
        ) { padding ->
            Box(Modifier.padding(padding).fillMaxSize()) {
                when (state.screen) {
                    "home" -> HomeContent(state)
                    "countries" -> CountriesContent(state)
                    "settings" -> SettingsContent(state)
                    "split" -> SplitContent(state)
                    "api" -> ApiContent(state)
                    "awg" -> AwgContent(state)
                    "dns" -> DnsContent(state)
                    "cert" -> CertContent(state)
                    "about" -> AboutContent(state)
                }
            }
        }
}

/** Своя рамка окна: заголовок с иконкой, перетаскивание и кнопки в стиле приложения. */
@Composable
private fun TitleBar(
    state: AppState,
    onMinimize: () -> Unit,
    onMaximize: () -> Unit,
    onClose: () -> Unit,
    onDragStart: () -> Unit,
    onDrag: () -> Unit,
    onDragEnd: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().height(40.dp).background(ProtonPalette.Cinder)
            // Точку захвата запоминаем в момент нажатия, а само окно ведём по
            // абсолютной позиции курсора на экране (см. WindowDragController).
            // Свой жест вместо detectDragGestures: у него порог срабатывания 18dp,
            // из-за чего окно начинает движение с заметной задержкой.
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    onDragStart()
                    val threshold = 3.dp.toPx()
                    var dragging = false
                    while (true) {
                        val event = awaitPointerEvent()
                        val change = event.changes.firstOrNull { it.id == down.id } ?: break
                        if (!change.pressed) break
                        if (event.type != PointerEventType.Move) continue
                        if (!dragging && (change.position - down.position).getDistance() < threshold) continue
                        dragging = true
                        change.consume()
                        onDrag()
                    }
                    if (dragging) onDragEnd()
                }
            }
            .pointerInput(Unit) {
                detectTapGestures(onDoubleTap = { onMaximize() })
            },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Spacer(Modifier.width(12.dp))
        Box(
            Modifier.size(20.dp).clip(RoundedCornerShape(6.dp)).background(ProtonPalette.CornflowerBlue),
            contentAlignment = Alignment.Center,
        ) {
            Icon(Icons.Rounded.PowerSettingsNew, null, tint = Color.White, modifier = Modifier.size(14.dp))
        }
        Spacer(Modifier.width(8.dp))
        Text(
            "PVPN-Next",
            color = ProtonPalette.CadetBlue,
            fontSize = 12.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.weight(1f),
        )
        WindowButton(Icons.Rounded.Remove, "Свернуть", ProtonPalette.CadetBlue, onMinimize)
        WindowButton(Icons.Rounded.CropSquare, "Развернуть", ProtonPalette.CadetBlue, onMaximize)
        WindowButton(Icons.Rounded.Close, "Закрыть", ProtonPalette.Mauvelous, onClose, danger = true)
    }
}

@Composable
private fun WindowButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    description: String,
    tint: Color,
    onClick: () -> Unit,
    danger: Boolean = false,
) {
    var hovered by remember { mutableStateOf(false) }
    Box(
        Modifier.size(width = 42.dp, height = 40.dp)
            .background(
                when {
                    hovered && danger -> Color(0xFFE5484D)
                    hovered -> ProtonPalette.Bastille
                    else -> Color.Transparent
                },
            )
            .pointerHoverIcon(androidx.compose.ui.input.pointer.PointerIcon.Hand)
            .clickable(onClick = onClick)
            .pointerInput(Unit) {
                awaitPointerEventScope {
                    while (true) {
                        val event = awaitPointerEvent()
                        hovered = event.type == androidx.compose.ui.input.pointer.PointerEventType.Enter ||
                            (event.type == androidx.compose.ui.input.pointer.PointerEventType.Move && hovered)
                        if (event.type == androidx.compose.ui.input.pointer.PointerEventType.Exit) hovered = false
                    }
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, description, tint = if (hovered && danger) Color.White else tint, modifier = Modifier.size(16.dp))
    }
}

@Composable
private fun BottomNav(state: AppState) {
    val items = listOf(
        Triple("home", "Главная", Icons.Rounded.PowerSettingsNew),
        Triple("countries", "Страны", Icons.Rounded.Public),
        Triple("settings", "Настройки", Icons.Rounded.Settings),
    )
    val root = when (state.screen) {
        "home" -> "home"
        "countries" -> "countries"
        else -> "settings"
    }
    NavigationBar(containerColor = ProtonPalette.BalticSea, tonalElevation = 0.dp) {
        items.forEach { (key, label, icon) ->
            NavigationBarItem(
                selected = root == key,
                onClick = { state.go(key) },
                icon = { Icon(icon, label, modifier = Modifier.size(22.dp)) },
                label = { Text(label, fontSize = 11.sp) },
                colors = NavigationBarItemDefaults.colors(
                    selectedIconColor = ProtonPalette.Portage,
                    selectedTextColor = ProtonPalette.Portage,
                    indicatorColor = ProtonPalette.Chambray,
                    unselectedIconColor = ProtonPalette.Dolphin,
                    unselectedTextColor = ProtonPalette.Dolphin,
                ),
            )
        }
    }
}

@Composable
fun ScreenHeader(title: String, onBack: (() -> Unit)? = null, trailing: @Composable (() -> Unit)? = null) {
    Row(
        Modifier.fillMaxWidth().padding(start = 4.dp, end = 12.dp, top = 8.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) {
            IconButton(onClick = onBack) { Icon(Icons.Rounded.ArrowBack, "Назад", tint = Color.White) }
        } else {
            Spacer(Modifier.width(12.dp))
        }
        Text(title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
        trailing?.invoke()
    }
}

@Composable
private fun HomeContent(state: AppState) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Spacer(Modifier.height(16.dp))
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Proton VPN-Next", style = MaterialTheme.typography.titleLarge)
                Text(
                    if (state.connected) "Подключено" else "Отключено",
                    color = if (state.connected) ProtonPalette.PuertoRico else ProtonPalette.Dolphin,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                )
            }
        }

        Spacer(Modifier.height(36.dp))

        ConnectButton(state)

        Spacer(Modifier.height(20.dp))
        ConnectStatusText(state)

        Spacer(Modifier.height(20.dp))

        val current = state.selected.ifBlank { state.settings.lastServer }
        val serverObj = remember(current, state.servers) { state.servers.firstOrNull { it.name == current } }
        Card(
            colors = CardDefaults.cardColors(containerColor = ProtonPalette.BalticSea),
            shape = RoundedCornerShape(20.dp),
            modifier = Modifier.fillMaxWidth(),
        ) {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                CountryBadge(serverObj?.country ?: "")
                Spacer(Modifier.width(14.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        if (serverObj != null) countryName(serverObj.country) else "Сервер не выбран",
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Text(
                        serverObj?.name ?: "Нажмите «Страны», чтобы выбрать",
                        style = MaterialTheme.typography.bodyMedium,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                TextButton(onClick = { state.go("countries") }) { Text("Сменить", color = ProtonPalette.Portage) }
            }
        }

        if (state.settings.recentServers.isNotEmpty()) {
            Spacer(Modifier.height(18.dp))
            Text("Недавние", color = ProtonPalette.Dolphin, fontSize = 12.sp, modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(8.dp))
            Column(Modifier.fillMaxWidth()) {
                state.settings.recentServers.take(4).forEach { name ->
                    RecentRow(name) {
                        state.selected = name
                        if (!state.connected) state.ensureLoginThenConnect(name)
                    }
                }
            }
        }

        if (state.error.isNotBlank()) {
            Spacer(Modifier.height(12.dp))
            Text(state.error, color = ProtonPalette.Mauvelous, fontSize = 13.sp, textAlign = TextAlign.Center)
        }
        Spacer(Modifier.height(24.dp))
    }
}

/**
 * Строка состояния под кнопкой. Вынесена в отдельную функцию: она читает state.log,
 * и при каждой новой строке журнала перерисовывается только этот текст, а не весь экран.
 */
@Composable
private fun ConnectStatusText(state: AppState) {
    val busy = state.busy
    val connected = state.connected
    Text(
        text = when {
            busy -> state.log.ifBlank { "Подключение…" }
            connected -> "VPN активен"
            else -> "Нажмите, чтобы подключиться"
        },
        style = MaterialTheme.typography.bodyMedium,
        textAlign = TextAlign.Center,
    )
}

@Composable
private fun RecentRow(name: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 4.dp).clip(RoundedCornerShape(12.dp))
            .background(ProtonPalette.BalticSea).clickable { onClick() }.padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(name, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
        Icon(Icons.Rounded.ChevronRight, null, tint = ProtonPalette.Dolphin)
    }
}

@Composable
fun CountryBadge(cc: String) {
    Box(
        Modifier.size(46.dp).clip(RoundedCornerShape(12.dp)).background(ProtonPalette.Bastille),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            cc.uppercase().ifBlank { "--" },
            color = ProtonPalette.Perano,
            fontWeight = FontWeight.Bold,
            fontSize = 14.sp,
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CountriesContent(state: AppState) {
    var query by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Выберите страну", onBack = { state.go("home") })
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("Поиск страны", color = ProtonPalette.Dolphin) },
            leadingIcon = { Icon(Icons.Rounded.Search, null, tint = ProtonPalette.Dolphin) },
            singleLine = true,
            shape = RoundedCornerShape(14.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = ProtonPalette.CornflowerBlue,
                unfocusedBorderColor = ProtonPalette.GunPowder,
                focusedContainerColor = ProtonPalette.BalticSea,
                unfocusedContainerColor = ProtonPalette.BalticSea,
                focusedTextColor = Color.White,
                unfocusedTextColor = Color.White,
            ),
            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
        )

        if (state.error.isNotBlank()) {
            Text(
                state.error,
                color = ProtonPalette.Mauvelous,
                fontSize = 13.sp,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
            )
        }

        val groups = remember(state.servers, query) {
            state.servers
                .groupBy { it.country.ifBlank { "??" } }
                .map { (cc, list) -> CountryGroup(cc, list.size, list.minOf { it.load }, list.any { it.free }) }
                .filter { g -> query.isBlank() || g.cc.contains(query.trim(), true) || countryName(g.cc).contains(query.trim(), true) }
                .sortedWith(compareByDescending<CountryGroup> { it.free }.thenByDescending { it.count })
        }

        if (groups.isEmpty()) {
            Column(
                Modifier.fillMaxSize().padding(32.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center,
            ) {
                Text("Список серверов пуст", style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(8.dp))
                Text("Загрузите список в Настройках или нажмите кнопку ниже", style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(12.dp))
                TextButton(onClick = {
                    state.run {
                        state.log("Гостевой вход…")
                        state.guestLogin { m -> state.log(m) }
                                                state.servers = state.fetchServers { m -> state.log(m) }
                        state.log("")
                    }
                }) { Text("Загрузить серверы", color = ProtonPalette.Portage) }
            }
        } else {
            LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 6.dp),
            ) {
                items(groups, key = { it.cc }) { g ->
                    Row(
                        Modifier.fillMaxWidth().padding(vertical = 4.dp)
                            .clip(RoundedCornerShape(16.dp)).background(ProtonPalette.BalticSea)
                            .clickable(enabled = !state.busy) {
                                if (!g.free) {
                                    state.error = "${countryName(g.cc)}: только подписка PRO, бесплатных серверов нет."
                                    return@clickable
                                }
                                val name = state.serverByCountry(g.cc)
                                if (name != null) {
                                    state.selected = name
                                    state.go("home")
                                    state.ensureLoginThenConnect(name)
                                } else {
                                    state.error = "${countryName(g.cc)}: нет доступных бесплатных серверов."
                                }
                            }
                            .padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        CountryBadge(g.cc)
                        Spacer(Modifier.width(14.dp))
                        Column(Modifier.weight(1f)) {
                            Text(countryName(g.cc), style = MaterialTheme.typography.titleMedium)
                            Text(
                                if (g.free) "${g.count} серверов" else "PRO · ${g.count} серверов",
                                style = MaterialTheme.typography.bodyMedium,
                                color = if (g.free) ProtonPalette.Dolphin else ProtonPalette.Portage,
                            )
                        }
                        if (g.free) Icon(Icons.Rounded.ChevronRight, null, tint = ProtonPalette.Dolphin)
                        else Text("PRO", color = ProtonPalette.Portage, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun SettingsRow(title: String, subtitle: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable { onClick() }.padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (subtitle.isNotBlank()) Text(subtitle, style = MaterialTheme.typography.bodyMedium)
        }
        Icon(Icons.Rounded.ChevronRight, null, tint = ProtonPalette.Dolphin)
    }
}

@Composable
fun SectionTitle(text: String) {
    Text(
        text.uppercase(),
        color = ProtonPalette.Dolphin,
        fontSize = 11.sp,
        fontWeight = FontWeight.Bold,
        modifier = Modifier.padding(start = 16.dp, top = 16.dp, bottom = 6.dp),
    )
}

@Composable
fun DividerLine() {
    HorizontalDivider(color = ProtonPalette.Bastille, thickness = 1.dp, modifier = Modifier.padding(horizontal = 16.dp))
}

private data class CountryGroup(val cc: String, val count: Int, val load: Int, val free: Boolean)
