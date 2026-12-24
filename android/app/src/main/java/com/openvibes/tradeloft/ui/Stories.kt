package com.openvibes.tradeloft.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.openvibes.tradeloft.data.Story
import com.openvibes.tradeloft.logic.Links
import com.openvibes.tradeloft.logic.Times
import com.openvibes.tradeloft.logic.Words
import com.openvibes.tradeloft.logic.realMinus

/** Opens a web page in the browser; says so when it can't. */
@Composable
fun rememberBrowser(model: Model): (String) -> Unit {
    val context = LocalContext.current
    return { url ->
        if (Links.isWeb(url)) {
            try {
                context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url)))
            } catch (_: android.content.ActivityNotFoundException) {
                model.say("No browser on this phone can open that.")
            }
        }
    }
}

/** A headline that opens its source, with who wrote it, whom it is about and which way it leans. */
@Composable
fun StoryRow(model: Model, story: Story, not: String? = null) {
    val browse = rememberBrowser(model)
    Column(Modifier.fillMaxWidth().clickable(enabled = Links.isWeb(story.url), onClickLabel = "Open the story") { browse(story.url) }.padding(vertical = 10.dp)) {
        Text(story.title, style = Type.strong)
        if (!story.why.isNullOrBlank()) Text(realMinus(story.why), style = Type.small, modifier = Modifier.padding(top = 2.dp))
        val others = if (story.copies > 1) " and ${Words.plural(story.copies - 1, "other")}" else ""
        Hint(
            listOf(story.source + others, Times.ago(story.at), if (story.kind == "filing") "company filing" else "").filter { it.isNotBlank() }.joinToString(", "),
            Modifier.padding(top = 2.dp),
        )
        val about = story.about.filter { it.id != not }.take(3).joinToString(", ") { it.symbol.ifBlank { it.name } }
        val lean = Words.lean(story.lean)
        if (lean != null || about.isNotBlank()) {
            Row(Modifier.padding(top = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                if (lean != null) {
                    val n = story.lean ?: 0
                    if (n != 0) Arrow(n > 0)
                    Text(lean, style = Type.small, modifier = Modifier.padding(start = if (n != 0) 6.dp else 0.dp, end = 10.dp))
                }
                if (about.isNotBlank()) Hint(about, Modifier.weight(1f))
            }
        }
    }
    Line()
}
