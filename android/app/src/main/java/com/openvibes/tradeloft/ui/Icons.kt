package com.openvibes.tradeloft.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.dp

/** Lucide (ISC, assets/licenses), except Today, which is the batten over its weight. */
object Icons {
    val Today by icon("M2 17C7 17 8 8 12 8S17 17 22 17 M9.500 8a2.500 2.500 0 1 0 5 0a2.500 2.500 0 1 0 -5 0Z")
    val Grid by icon("M4 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M15 3h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M15 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1h-5a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Z M4 14h5a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-5a1 1 0 0 1 1-1Z")
    val Star by icon("M12 2.500 15 8.700 21.800 9.700 16.900 14.500 18 21.300 12 18.100 6 21.300 7.100 14.500 2.200 9.700 9 8.700Z")
    val Case by icon("M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16 M4 6h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z")
    val Page by icon("M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z M14 2v4a2 2 0 0 0 2 2h4 M16 13H8 M16 17H8")
    val Person by icon("M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2 M8 7a4 4 0 1 0 8 0a4 4 0 1 0 -8 0Z")
    val Bell by icon("M10.268 21a2 2 0 0 0 3.464 0 M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326")
    val Search by icon("M3 11a8 8 0 1 0 16 0a8 8 0 1 0 -16 0Z M21 21l-4.300-4.300")
    val Add by icon("M5 12h14 M12 5v14")
    val Check by icon("M20 6 9 17l-5-5")
    val Close by icon("M18 6 6 18 M6 6l12 12")
    val Back by icon("M12 19l-7-7 7-7 M19 12H5")
    val Down by icon("M6 9l6 6 6-6")
    val More by icon("M11 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0Z M18 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0Z M4 12a1 1 0 1 0 2 0a1 1 0 1 0 -2 0Z")
    val Edit by icon("M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z M15 5l4 4")
    val Eye by icon("M2.062 12.348a1 1 0 0 1 0-.696 10.750 10.750 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.750 10.750 0 0 1-19.876 0 M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0Z")
    val Send by icon("M22 2 11 13 M22 2l-7 20-4-9-9-4Z")
    val Globe by icon("M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0Z M12 2a14.500 14.500 0 0 0 0 20 14.500 14.500 0 0 0 0-20 M2 12h20")
    val Sliders by icon("M21 4h-7 M10 4H3 M21 12h-9 M8 12H3 M21 20h-5 M12 20H3 M14 2v4 M8 10v4 M16 18v4")
    val List by icon("M8 6h13 M8 12h13 M8 18h13 M3 6h.01 M3 12h.01 M3 18h.01")
    val History by icon("M3 12a9 9 0 1 0 9-9 9.750 9.750 0 0 0-6.740 2.740L3 8 M3 3v5h5 M12 7v5l4 2")

    private fun icon(d: String) = lazy(LazyThreadSafetyMode.NONE) {
        ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
            .addPath(
                pathData = PathParser().parsePathString(d).toNodes(),
                stroke = SolidColor(Color.Black),
                strokeLineWidth = 2f,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
            .build()
    }
}
