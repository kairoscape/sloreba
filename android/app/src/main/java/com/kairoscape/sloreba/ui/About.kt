package com.kairoscape.sloreba.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import com.kairoscape.sloreba.play.Trouble
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private const val SOURCE = "https://github.com/kairoscape/sloreba"
private const val PRIVACY = "$SOURCE/blob/main/docs/privacy.md"

/** What it does with your data, and whose work is in it. */
@Composable
fun ColumnScope.AboutSheet() {
    val look = LocalLook.current
    val context = LocalContext.current
    var licences by remember { mutableStateOf(false) }
    BackHandler(licences) { licences = false }
    if (licences) return Licences()
    val version = remember { context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty() }
    Column(Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp, bottom = 12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(18.dp), verticalAlignment = Alignment.CenterVertically) {
            Snail(Modifier.size(72.dp, 56.dp))
            Column {
                Words("Sloreba $version", size = 20)
                Words("Some moments need a slower song.", size = 15, color = look.muted, lines = 2)
            }
        }
        Words(
            "Your music and pictures stay on this phone. Sloreba can't go online, shows no ads and collects nothing.",
            Modifier.padding(top = 14.dp), 16, look.muted, lines = 6,
        )
    }
    SheetRow("Privacy policy", "", Icon.Chevron, false) { visit(context, PRIVACY) }
    SheetRow("Source code", "", Icon.Chevron, false) { visit(context, SOURCE) }
    SheetRow("Licences", "", Icon.Chevron, false) { licences = true }
    Words("Made by Kairoscape Innovations", Modifier.padding(start = 26.dp, top = 10.dp, bottom = 16.dp), 14, look.muted)
}

private fun visit(context: Context, address: String) = try {
    context.startActivity(Intent(Intent.ACTION_VIEW, address.toUri()))
} catch (_: ActivityNotFoundException) {                     // a phone without a browser
    Trouble.now.value = address
}

private const val MINE = "Sloreba is free software under the GNU General Public License, version 3. You may use, study, share and change it. " +
    "It comes with no warranty."
private const val OTHERS = "Also inside, under the Apache License 2.0: AndroidX, Jetpack Compose and Media3 (The Android Open Source Project), " +
    "Kotlin and its coroutines (JetBrains), Guava (The Guava Authors)."

/** The texts come from assets/licences. */
@Composable
private fun Licences() {
    val context = LocalContext.current
    val parts by produceState(emptyList<String>()) {
        value = withContext(Dispatchers.IO) {
            fun text(name: String) = context.assets.open("licences/$name").bufferedReader().use { it.readText() }
                .split("\n\n").map { it.trim().replace(Regex("\\s*\n\\s*"), " ").trim('-', ' ') }.filter(String::isNotEmpty)
            listOf(MINE) + text("Rubber-Band.txt") + OTHERS + text("OFL.txt") + text("Apache-2.0.txt") + text("GPL-3.0.txt")
        }
    }
    LazyColumn(Modifier.padding(horizontal = 26.dp, vertical = 14.dp)) {
        items(parts) { Words(it, Modifier.padding(bottom = 12.dp), 14, LocalLook.current.muted, lines = Int.MAX_VALUE) }
    }
}
