package com.kairoscape.sloreba.ui

import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.drag
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex

/** before: where it was when the finger came. key: stays the same while rows change places; the same song may be there twice. */
private class Movable<T>(val key: String, val value: T, val before: Int)

private fun <T> rows(items: List<T>, name: (T) -> Long): List<Movable<T>> {
    val seen = HashMap<Long, Int>()
    return items.mapIndexed { i, it -> name(it).let { n -> Movable("$n ${seen.merge(n, 1, Int::plus)}", it, i) } }
}

/**
 * A list whose rows can be dragged to another place by their handle. onMove: from where to where, when the finger
 * lets go. A screen reader offers "up" and "down" instead.
 */
@Composable
fun <T> Reorder(
    items: List<T>, name: (T) -> Long, state: LazyListState, canMove: Boolean, onMove: (Int, Int) -> Unit, modifier: Modifier = Modifier,
    padding: PaddingValues = PaddingValues(12.dp), row: @Composable (item: T, at: Int, handle: @Composable () -> Unit) -> Unit,
) {
    var local by remember(items) { mutableStateOf(rows(items, name)) }
    var held by remember(items) { mutableStateOf<String?>(null) }
    var y by remember(items) { mutableFloatStateOf(0f) }                              // how far the held one is from its place
    val moved by rememberUpdatedState(onMove)
    val touch = LocalHapticFeedback.current

    fun settle() {
        val key = held ?: return
        val inside = state.layoutInfo
        val me = inside.visibleItemsInfo.firstOrNull { it.key == key } ?: return
        val middle = me.offset + y + me.size / 2f
        val other = inside.visibleItemsInfo.firstOrNull { it.key != key && middle > it.offset && middle < it.offset + it.size } ?: return
        if (me.index == state.firstVisibleItemIndex || other.index == state.firstVisibleItemIndex) {
            state.requestScrollToItem(state.firstVisibleItemIndex, state.firstVisibleItemScrollOffset)       // or the list follows the row
        }
        local = local.toMutableList().apply { add(other.index, removeAt(me.index)) }
        y += me.offset - (if (other.index > me.index) other.offset + other.size - me.size else other.offset)
        touch.performHapticFeedback(HapticFeedbackType.SegmentTick)
    }
    // Held against the edge, the list goes on by itself.
    LaunchedEffect(held) {
        val key = held ?: return@LaunchedEffect
        while (true) {
            withFrameNanos { }
            val inside = state.layoutInfo
            val me = inside.visibleItemsInfo.firstOrNull { it.key == key } ?: continue
            val top = me.offset + y - inside.viewportStartOffset
            val low = inside.viewportEndOffset - (me.offset + y + me.size)
            val by = if (top < 0) top else if (low < 0) -low else 0f
            if (by != 0f) {
                y += state.scrollBy((by * .2f).coerceIn(-24f, 24f))
                settle()
            }
        }
    }
    LazyColumn(modifier, state, padding, verticalArrangement = Arrangement.Center) {
        itemsIndexed(local, key = { _, it -> it.key }) { at, it ->
            val mine = held == it.key
            Box(if (mine) Modifier.zIndex(1f).graphicsLayer { translationY = y; alpha = .92f } else Modifier.animateItem(fadeInSpec = null, fadeOutSpec = null)) {
                row(it.value, at) {
                    if (canMove) Box(
                        Modifier.size(44.dp).semantics {
                            contentDescription = "Move"
                            customActions = listOfNotNull(
                                if (at > 0) CustomAccessibilityAction("Up") { moved(at, at - 1); true } else null,
                                if (at < local.lastIndex) CustomAccessibilityAction("Down") { moved(at, at + 1); true } else null,
                            )
                        }.pointerInput(items, it.key) {
                            awaitEachGesture {                       // at once: a handle is for nothing else, not for holding it long
                                val down = awaitFirstDown()
                                down.consume()
                                y = 0f
                                held = it.key
                                touch.performHapticFeedback(HapticFeedbackType.LongPress)
                                val whole = try {
                                    drag(down.id) { change ->
                                        y += change.positionChange().y
                                        change.consume()
                                        settle()
                                    }
                                } finally {
                                    held = null
                                }
                                val to = local.indexOfFirst { l -> l.key == it.key }
                                if (!whole) local = rows(items, name) else if (to >= 0 && to != it.before) moved(it.before, to)
                            }
                        },
                        Alignment.Center,
                    ) { Line(Icon.Handle, LocalLook.current.muted, 20.dp) }
                }
            }
        }
    }
}
