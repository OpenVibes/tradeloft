@file:OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)

package com.openvibes.tradeloft.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Api
import kotlinx.coroutines.delay

enum class Look { Plain, Main, Danger }

val Rounded = RoundedCornerShape(10.dp)

/** The room at the sides of every screen. */
val Side = 16.dp

/** [Look.Main] is yellow: one a screen at most, for what is the person's turn. */
@Composable
fun Btn(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, look: Look = Look.Plain, enabled: Boolean = true, icon: ImageVector? = null) {
    val ink = when (look) {
        Look.Main -> Loft.onButton
        Look.Danger -> Loft.down
        Look.Plain -> Loft.chalk
    }
    Row(
        modifier.alpha(if (enabled) 1f else 0.5f).clip(Rounded).background(if (look == Look.Main) Loft.button else if (Loft.simple) Loft.floor else Loft.panel)
            .border(1.dp, if (look == Look.Main) Loft.button else Loft.line, Rounded)
            .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
            .defaultMinSize(minHeight = 48.dp).padding(horizontal = 14.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.Center,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            Icon(icon, null, Modifier.size(18.dp), tint = ink)
            Spacer(Modifier.width(8.dp))
        }
        Text(text, style = Type.strong, color = ink, textAlign = TextAlign.Center)
    }
}

/** Text that does something, with room for a finger. */
@Composable
fun TextLink(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, color: Color = Loft.chalk) {
    Box(modifier.clip(Rounded).clickable(role = Role.Button, onClick = onClick).defaultMinSize(minWidth = 48.dp, minHeight = 48.dp), contentAlignment = Alignment.CenterStart) {
        Text(text, Modifier.padding(vertical = 6.dp), style = Type.label, color = color, textDecoration = androidx.compose.ui.text.style.TextDecoration.Underline)
    }
}

@Composable
fun Panel(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, pad: Dp = 14.dp, color: Color = if (Loft.simple) Loft.floor else Loft.panel, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().clip(Rounded).background(color).border(1.dp, Loft.line, Rounded)
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(pad),
        content = content,
    )
}

/** One of a few, side by side; [scroll] when they may not fit. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun Segmented(options: List<Pair<String, String>>, value: String, onPick: (String) -> Unit, modifier: Modifier = Modifier, scroll: Boolean = false) {
    Row(
        modifier.clip(Rounded).background(Loft.deep).border(1.dp, Loft.line, Rounded)
            .then(if (scroll) Modifier.horizontalScroll(rememberScrollState()) else Modifier.height(IntrinsicSize.Min)).padding(2.dp),
    ) {
        options.forEach { (id, label) ->
            val on = id == value
            val view = remember { BringIntoViewRequester() }
            if (scroll) LaunchedEffect(on) { if (on) view.bringIntoView() }
            Box(
                (if (scroll) Modifier.bringIntoViewRequester(view) else Modifier.weight(1f).fillMaxHeight())
                    .clip(RoundedCornerShape(8.dp)).background(if (on) Loft.line else Color.Transparent)
                    .selectable(selected = on, role = Role.RadioButton) { if (!on) onPick(id) }
                    .defaultMinSize(minHeight = 48.dp).padding(horizontal = if (scroll) 10.dp else 4.dp, vertical = 6.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(label, style = Type.label, color = if (on) Loft.chalk else Loft.quiet, textAlign = TextAlign.Center, maxLines = if (scroll) 1 else 2)
            }
        }
    }
}

/** A choice from a longer list, opened in a sheet. */
@Composable
fun Choice(label: String, options: List<Pair<String, String>>, value: String, onPick: (String) -> Unit, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    val shown = options.firstOrNull { it.first == value }?.second.orEmpty()
    Column(modifier.fillMaxWidth()) {
        Text(label, style = Type.label, modifier = Modifier.padding(bottom = 6.dp))
        Row(
            Modifier.fillMaxWidth().clip(Rounded).background(Loft.deep).border(1.dp, Loft.edge, Rounded)
                .clickable(onClickLabel = "Change", role = Role.DropdownList) { open = true }
                .semantics { contentDescription = "$label: $shown" }
                .defaultMinSize(minHeight = 52.dp).padding(horizontal = 14.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(shown, style = Type.body, modifier = Modifier.weight(1f))
            Icon(Icons.Down, null, tint = Loft.quiet)
        }
    }
    if (open) {
        Sheet(label, { open = false }) {
            options.forEach { (id, name) ->
                MenuRow(name, chosen = id == value) {
                    open = false
                    onPick(id)
                }
            }
        }
    }
}

@Composable
fun Field(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    modifier: Modifier = Modifier,
    hint: String? = null,
    password: Boolean = false,
    keyboard: KeyboardType = KeyboardType.Text,
    lines: Int = 1,
    onDone: (() -> Unit)? = null,
) {
    Column(modifier.fillMaxWidth()) {
        Text(label, style = Type.label, modifier = Modifier.padding(bottom = 6.dp))
        OutlinedTextField(
            value = value,
            onValueChange = onChange,
            modifier = Modifier.fillMaxWidth().semantics { contentDescription = label },
            singleLine = lines == 1,
            minLines = lines,
            textStyle = Type.body,
            shape = Rounded,
            placeholder = hint?.let { { Text(it, style = Type.body, color = Loft.quiet.copy(alpha = 0.75f)) } },
            visualTransformation = if (password) PasswordVisualTransformation() else VisualTransformation.None,
            keyboardOptions = KeyboardOptions(
                keyboardType = if (password) KeyboardType.Password else keyboard,
                capitalization = if (keyboard == KeyboardType.Text && !password) KeyboardCapitalization.Sentences else KeyboardCapitalization.None,
                autoCorrectEnabled = keyboard == KeyboardType.Text && !password,
            ),
            keyboardActions = KeyboardActions(onDone = onDone?.let { { it() } }, onGo = onDone?.let { { it() } }),
            colors = OutlinedTextFieldDefaults.colors(
                unfocusedBorderColor = Loft.edge, focusedBorderColor = Loft.chalk, cursorColor = Loft.chalk,
                unfocusedContainerColor = Loft.deep, focusedContainerColor = Loft.deep,
            ),
        )
    }
}

/** The top of a screen: its name, and the way back when it was opened from somewhere. */
@Composable
fun Header(title: String, back: (() -> Unit)? = null, trailing: @Composable RowScope.() -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().padding(start = if (back != null) 4.dp else Side, end = 4.dp, top = 6.dp, bottom = 4.dp).defaultMinSize(minHeight = 52.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (back != null) IconBtn(Icons.Back, "Back", back)
        Text(
            title, style = if (back != null) Type.heading else Type.title, maxLines = 2, overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f).semantics { heading() },
        )
        trailing()
    }
}

@Composable
fun IconBtn(icon: ImageVector, label: String, onClick: () -> Unit, tint: Color = Loft.chalk) {
    IconButton(onClick = onClick, modifier = Modifier.size(48.dp)) { Icon(icon, label, tint = tint) }
}

@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier, trailing: @Composable () -> Unit = {}) {
    Row(modifier.fillMaxWidth().padding(top = 26.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(text, style = Type.heading, modifier = Modifier.weight(1f).semantics { heading() })
        trailing()
    }
}

@Composable
fun Hint(text: String, modifier: Modifier = Modifier, color: Color = Loft.quiet) = Text(text, style = Type.small, color = color, modifier = modifier)

/** Nothing here yet, said calmly, with a duck. */
@Composable
fun Empty(title: String, text: String = "", modifier: Modifier = Modifier, action: @Composable () -> Unit = {}) {
    Column(modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        if (!Loft.simple) DuckMark(Modifier.padding(bottom = 12.dp).size(width = 45.dp, height = 30.dp), Loft.quiet)
        Text(title, style = Type.name, textAlign = TextAlign.Center)
        if (text.isNotBlank()) Text(text, style = Type.body, color = Loft.quiet, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 4.dp))
        Spacer(Modifier.height(14.dp))
        action()
    }
}

/** What went wrong and a way to try again. */
@Composable
fun Trouble(message: String, retry: (() -> Unit)?, modifier: Modifier = Modifier) {
    Panel(modifier) {
        Text(message, style = Type.body)
        if (retry != null) Btn("Try again", retry, Modifier.padding(top = 10.dp))
    }
}

/** Nothing for half a second: most answers are quicker than that. */
@Composable
fun Loading(modifier: Modifier = Modifier) {
    var shown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) {
        delay(500)
        shown = true
    }
    if (shown) Text("Loading…", style = Type.body, color = Loft.quiet, modifier = modifier.padding(vertical = 16.dp))
}

/** One row of a list that opens something. */
@Composable
fun OpenRow(title: String, detail: String? = null, onClick: (() -> Unit)?, icon: ImageVector? = null, attention: Boolean = false, side: Dp = 0.dp, trailing: @Composable () -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .defaultMinSize(minHeight = 56.dp).padding(horizontal = side, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            Icon(icon, null, Modifier.size(22.dp), tint = Loft.quiet)
            Spacer(Modifier.width(14.dp))
        }
        if (attention) {
            Dot(Loft.look)
            Spacer(Modifier.width(10.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(title, style = Type.strong)
            if (!detail.isNullOrBlank()) Text(detail, style = Type.small, color = Loft.quiet)
        }
        trailing()
    }
}

@Composable
fun Dot(color: Color, modifier: Modifier = Modifier) = Box(modifier.size(9.dp).clip(androidx.compose.foundation.shape.CircleShape).background(color))

@Composable
fun Line(modifier: Modifier = Modifier) = Box(modifier.fillMaxWidth().height(1.dp).background(Loft.line))

/** A label with its value at the end of the line; long values wrap under it. */
@Composable
fun Fact(label: String, value: String, modifier: Modifier = Modifier, detail: String = "") {
    Row(modifier.fillMaxWidth().semantics(mergeDescendants = true) {}.padding(vertical = 7.dp)) {
        Column(Modifier.weight(1f).padding(end = 12.dp)) {
            Text(label, style = Type.body, color = Loft.quiet)
            if (detail.isNotBlank()) Text(detail, style = Type.tiny, color = Loft.quiet)
        }
        Text(value, style = Type.strong, textAlign = TextAlign.End, modifier = Modifier.widthIn(max = 180.dp))
    }
}

/** A small word in a frame: a mark, a tag, a state. */
@Composable
fun Tag(text: String, color: Color = Loft.quiet, modifier: Modifier = Modifier) {
    Text(
        text, style = Type.tiny, color = if (color == Loft.look) Loft.look else Loft.chalk,
        modifier = modifier.border(1.dp, color, RoundedCornerShape(6.dp)).padding(horizontal = 7.dp, vertical = 2.dp),
    )
}

/** A tick box with its label; the whole row is the target. */
@Composable
fun Tick(checked: Boolean, label: String, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().toggleable(value = checked, role = Role.Checkbox, onValueChange = onChange)
            .defaultMinSize(minHeight = 48.dp).padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        val shape = RoundedCornerShape(5.dp)
        Box(
            Modifier.size(22.dp).clip(shape).background(if (checked) Loft.chalk else Loft.deep).border(1.5.dp, if (checked) Loft.chalk else Loft.edge, shape),
            contentAlignment = Alignment.Center,
        ) { if (checked) Icon(Icons.Check, null, Modifier.size(16.dp), tint = Loft.floor) }
        Spacer(Modifier.width(12.dp))
        Text(label, style = Type.body, modifier = Modifier.weight(1f))
    }
}

/** On or off. The label is read out with it when [label] is given. */
@Composable
fun Toggle(on: Boolean, label: String, onChange: (Boolean) -> Unit) {
    Switch(
        on, onChange, Modifier.semantics { contentDescription = label },
        colors = SwitchDefaults.colors(
            checkedThumbColor = Loft.floor, checkedTrackColor = Loft.chalk, checkedBorderColor = Loft.chalk,
            uncheckedThumbColor = Loft.edge, uncheckedTrackColor = Loft.deep, uncheckedBorderColor = Loft.edge,
        ),
    )
}

@Composable
fun MenuRow(text: String, chosen: Boolean = false, look: Look = Look.Plain, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(Rounded).clickable(role = Role.Button, onClick = onClick).defaultMinSize(minHeight = 52.dp).padding(horizontal = 4.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, style = Type.body, color = if (look == Look.Danger) Loft.down else Loft.chalk, modifier = Modifier.weight(1f))
        if (chosen) Icon(Icons.Check, "Chosen", tint = Loft.chalk)
    }
}

/** Something to fill in or choose from, from the bottom of the screen. */
@Composable
fun Sheet(title: String, close: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    ModalBottomSheet(
        onDismissRequest = close,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = Loft.sheet,
        contentColor = Loft.chalk,
        shape = RoundedCornerShape(topStart = 10.dp, topEnd = 10.dp),
        tonalElevation = 0.dp,
    ) {
        Column(
            Modifier.fillMaxWidth().imePadding().navigationBarsPadding().verticalScroll(rememberScrollState()).padding(start = Side, end = Side, bottom = 20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(title, style = Type.heading, modifier = Modifier.semantics { heading() })
            content()
        }
    }
}

/** The usual page: scrolls, keeps the sides free, and ends with some room. */
@Composable
fun ScrollPage(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(start = Side, end = Side, bottom = 32.dp), content = content)
}

/** The main button of a form. The form stays, with what was typed, until the server has taken it; a refusal is said right here. */
@Composable
fun Submit(model: Model, text: String, done: String, enabled: Boolean, close: () -> Unit, icon: ImageVector? = null, block: suspend (Api) -> Unit) {
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    error?.let { Text(it, style = Type.body, color = Loft.down) }
    Btn(if (busy) "One moment…" else text, {
        busy = true
        error = null
        model.act(done, failed = {
            error = it
            busy = false
        }, then = close, block = block)
    }, Modifier.fillMaxWidth(), Look.Main, enabled = enabled && !busy, icon = icon)
}

/** A line that matters more than what's around it. */
@Composable
fun Banner(text: String, color: Color, modifier: Modifier = Modifier) {
    Text(text, style = Type.body, color = color, modifier = modifier.padding(top = 10.dp).fillMaxWidth().clip(Rounded).background(color.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 9.dp))
}
