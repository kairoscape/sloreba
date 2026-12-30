package com.kairoscape.sloreba.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

private const val MANY = 40                      // fewer songs than this are scrolled through in no time

/** Seen while a long list moves: pulled, it goes through all of it at once, and says at which letter it is. */
@Composable
fun BoxScope.Rail(list: LazyListState, count: Int, label: (Int) -> String) {
    if (count < MANY) return
    val look = LocalLook.current
    var held by remember { mutableStateOf(false) }
    var seen by remember { mutableStateOf(false) }
    var high by remember { mutableIntStateOf(1) }
    val all by rememberUpdatedState(count)
    LaunchedEffect(list.isScrollInProgress, held) {
        if (list.isScrollInProgress || held) seen = true
        else {
            delay(1400)
            seen = false
        }
    }
    val alpha by animateFloatAsState(if (seen) 1f else 0f, tween(if (seen) 120 else 500), label = "rail")
    val page = list.layoutInfo.visibleItemsInfo.size.coerceAtLeast(1)
    val at = (list.firstVisibleItemIndex / (count - page).coerceAtLeast(1).toFloat()).coerceIn(0f, 1f)
    Box(Modifier.align(Alignment.CenterEnd).fillMaxHeight().padding(vertical = 6.dp).width(28.dp).onSizeChanged { high = it.height }.alpha(alpha).clearAndSetSemantics { }) {
        Box(
            Modifier.align(Alignment.TopEnd).offset { IntOffset(0, (at * (high - 56.dp.roundToPx())).roundToInt()) }.size(28.dp, 56.dp).pointerInput(Unit) {
                var place = 0f
                detectVerticalDragGestures(
                    onDragStart = { held = true; place = list.firstVisibleItemIndex / all.toFloat() * high },
                    onDragEnd = { held = false }, onDragCancel = { held = false },
                ) { change, by ->
                    change.consume()
                    place = (place + by).coerceIn(0f, high.toFloat())
                    list.requestScrollToItem((place / (high - 56.dp.toPx()).coerceAtLeast(1f) * all).toInt().coerceIn(0, all - 1))
                }
            },
            Alignment.CenterEnd,
        ) { Box(Modifier.padding(end = 4.dp).width(if (held) 6.dp else 4.dp).height(48.dp).clip(CircleShape).background(if (held) look.accent else look.muted)) }
    }
    if (held) Box(Modifier.align(Alignment.Center).size(76.dp).clip(CircleShape).background(look.menu), Alignment.Center) {
        Words(label(list.firstVisibleItemIndex.coerceIn(0, count - 1)), size = 32)
    }
}
