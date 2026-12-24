package com.openvibes.tradeloft

import com.openvibes.tradeloft.data.LoftJson

fun resource(path: String): String = checkNotNull(object {}.javaClass.classLoader!!.getResourceAsStream(path)) { "missing $path" }.bufferedReader().use { it.readText() }

/** An answer of the demo server, read the way the app reads it. */
inline fun <reified T> sample(name: String): T = LoftJson.decodeFromString<T>(resource("samples/$name.json"))
