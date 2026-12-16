package dev.whysoezzy.meet.ingestion

import tools.jackson.databind.JsonNode
import java.text.Normalizer
import java.math.BigDecimal
import java.util.Locale

internal object TimepadVenueMatcher {
    enum class RoadType { STREET, AVENUE }
    data class Venue(
        val road: String,
        val house: String,
        val structure: String?,
        val corpus: String? = null,
        val roadType: RoadType = RoadType.STREET,
    )
    private data class Road(val name: String, val type: RoadType)
    private data class House(val number: String, val corpus: String?, val structure: String?)
    private enum class Kind { WORD, NUMBER, SPACE, COMMA, DOT, HYPHEN }
    private data class Token(val kind: Kind, val value: String)
    data class Candidate(
        val coordinates: Coordinates?,
        val venue: Venue?,
        val eligibleMetadata: Boolean,
        val numericPoint: Pair<BigDecimal, BigDecimal>?,
    )

    fun parseInput(address: String): Venue? {
        var text = normalize(address, 2048) ?: return null
        text = text.replaceFirst(Regex("^россия, *"), "")
            .replaceFirst(Regex("^(?:москва|г\\. москва|город москва), *"), "")
        val tokens = tokenize(text) ?: return null
        // Supported road stems contain no numbers, so there is one possible split.
        val number = tokens.indexOfFirst { it.kind == Kind.NUMBER }
        if (number < 0) return null
        var houseStart = number
        var before = number - 1
        if (before >= 0 && tokens[before].kind == Kind.SPACE) before--
        if (before >= 0 && tokens[before].value == "дом") houseStart = before
        if (before >= 1 && tokens[before].kind == Kind.DOT && tokens[before - 1].value == "д") {
            houseStart = before - 1
        }
        var roadEnd = houseStart
        if (roadEnd == 0 || tokens[roadEnd - 1].kind !in setOf(Kind.SPACE, Kind.COMMA)) return null
        if (tokens[roadEnd - 1].kind == Kind.SPACE) roadEnd--
        if (roadEnd > 0 && tokens[roadEnd - 1].kind == Kind.COMMA) roadEnd--
        if (roadEnd > 0 && tokens[roadEnd - 1].kind == Kind.SPACE) roadEnd--
        val road = parseRoad(tokens.subList(0, roadEnd), requireType = false) ?: return null
        val house = parseHouse(tokens.subList(houseStart, tokens.size)) ?: return null
        return venue(road, house)
    }

    fun parseCandidate(node: JsonNode): Candidate {
        val address = node.path("address")
        val quality = node.path("matchquality")
        val road = normalize(text(address.path("road")), 128)?.let(::tokenize)
            ?.let { parseRoad(it, requireType = true) }
        val house = normalize(text(address.path("house_number")), 128)?.let(::tokenize)?.let(::parseHouse)
        val venue = if (road != null && house != null) venue(road, house) else null
        val latitude = decimal(node.path("lat"))
        val longitude = decimal(node.path("lon"))
        val point = if (latitude != null && longitude != null &&
            latitude >= BigDecimal("-90") && latitude <= BigDecimal("90") &&
            longitude >= BigDecimal("-180") && longitude <= BigDecimal("180") &&
            TimepadCoordinateEnrichment.valid(latitude.toDouble(), longitude.toDouble())
        ) Coordinates(latitude.toDouble(), longitude.toDouble()) else null
        val metadata = text(address.path("country_code")) == "ru" &&
            normalize(text(address.path("city")), 128) == "москва" &&
            text(quality.path("matchcode")) == "exact" &&
            text(quality.path("matchtype")) == "point" &&
            text(quality.path("matchlevel")) in setOf("building", "venue")
        val numericPoint = if (point != null) latitude!! to longitude!! else null
        return Candidate(point, venue, metadata, numericPoint)
    }

    fun select(expected: Venue, candidates: List<Candidate>): Coordinates? {
        if (candidates.isEmpty() || candidates.size > 2) return null
        if (candidates.any {
                !it.eligibleMetadata || it.venue != expected || it.coordinates == null || it.numericPoint == null
            }
        ) return null
        val first = candidates.first().coordinates!!
        val numeric = candidates.first().numericPoint!!
        return first.takeIf {
            candidates.all { candidate ->
                candidate.numericPoint!!.first.compareTo(numeric.first) == 0 &&
                    candidate.numericPoint.second.compareTo(numeric.second) == 0
            }
        }
    }

    private fun venue(road: Road, house: House) =
        Venue(road.name, house.number, house.structure, house.corpus, road.type)

    private fun parseRoad(tokens: List<Token>, requireType: Boolean): Road? {
        var start = 0
        var end = tokens.size
        var type: RoadType? = null
        if (end == 0) return null
        when (tokens[0].value) {
            "улица", "проспект" -> {
                type = if (tokens[0].value == "улица") RoadType.STREET else RoadType.AVENUE
                if (end < 3 || tokens[1].kind != Kind.SPACE) return null
                start = 2
            }
            "ул" -> {
                if (end < 3 || tokens[1].kind != Kind.DOT) return null
                type = RoadType.STREET
                start = if (tokens[2].kind == Kind.SPACE) 3 else 2
            }
        }
        val suffixSize = when {
            end >= 2 && tokens[end - 1].kind == Kind.DOT && tokens[end - 2].value == "ул" -> 2
            tokens[end - 1].value in setOf("улица", "проспект") -> 1
            else -> 0
        }
        if (suffixSize > 0) {
            if (type != null || end <= suffixSize || tokens[end - suffixSize - 1].kind != Kind.SPACE) return null
            type = if (tokens[end - suffixSize].value == "проспект") RoadType.AVENUE else RoadType.STREET
            end -= suffixSize + 1
        }
        if (start >= end || (requireType && type == null)) return null
        for (index in start until end) {
            val token = tokens[index]
            if ((index - start) % 2 == 0) {
                if (token.kind != Kind.WORD || token.value in reservedRoadWords ||
                    token.value.endsWith("улица")
                ) return null
            } else if (token.kind !in setOf(Kind.SPACE, Kind.HYPHEN)) return null
        }
        if ((end - start) % 2 == 0) return null
        val stem = tokens.subList(start, end).joinToString("") { it.value }
        if (stem.split(' ').any { it in unsupportedTypes }) return null
        return Road(stem, type ?: RoadType.STREET)
    }

    private fun parseHouse(tokens: List<Token>): House? {
        var index = 0
        fun take(value: String): Boolean =
            (index < tokens.size && tokens[index].value == value).also { if (it) index++ }
        fun space() = take(" ")
        fun number(): String? {
            val token = tokens.getOrNull(index) ?: return null
            if (token.kind != Kind.NUMBER || token.value.length > 6 || token.value[0] == '0') return null
            index++
            return token.value
        }
        if (take("дом")) {
            if (!space()) return null
        } else if (take("д")) {
            if (!take(".")) return null
            space()
        }
        val base = number() ?: return null
        var corpus: String? = null
        var structure: String? = null
        // At most two components, in corpus then structure order.
        repeat(2) {
            if (index == tokens.size) return House(base, corpus, structure)
            val separated = space() || take(",").also { if (it) space() }
            val marker = tokens.getOrNull(index++)?.value ?: return null
            val isCorpus = marker in setOf("к", "корп", "корпус")
            val isStructure = marker in setOf("с", "стр", "строение")
            if ((!isCorpus && !isStructure) || structure != null || (isCorpus && corpus != null)) return null
            val dotted = take(".")
            val spaced = space()
            if ((marker == "корп" && !dotted) ||
                (marker in setOf("корпус", "строение", "с") && dotted)
            ) return null
            val compact = marker == "к" || marker == "с"
            if (!compact && (!separated || !spaced)) return null
            if (isCorpus) corpus = number() ?: return null else structure = number() ?: return null
        }
        return House(base, corpus, structure).takeIf { index == tokens.size }
    }

    private fun tokenize(text: String): List<Token>? {
        val result = ArrayList<Token>()
        var index = 0
        while (index < text.length) {
            val start = index
            val point = text.codePointAt(index)
            val kind = when {
                Character.isLetter(point) || Character.getType(point) in markTypes -> Kind.WORD
                point in '0'.code..'9'.code -> Kind.NUMBER
                point == ' '.code -> Kind.SPACE
                point == ','.code -> Kind.COMMA
                point == '.'.code -> Kind.DOT
                point == '-'.code -> Kind.HYPHEN
                else -> return null
            }
            index += Character.charCount(point)
            if (kind == Kind.WORD || kind == Kind.NUMBER) {
                while (index < text.length) {
                    val next = text.codePointAt(index)
                    val same = if (kind == Kind.NUMBER) next in '0'.code..'9'.code
                    else Character.isLetter(next) || Character.getType(next) in markTypes
                    if (!same) break
                    index += Character.charCount(next)
                }
            }
            result.add(Token(kind, text.substring(start, index)))
        }
        return result
    }

    private fun normalize(value: String?, maximum: Int): String? {
        if (value == null || value.length > maximum * 2 || value.codePointCount(0, value.length) > maximum ||
            value.codePoints().anyMatch { Character.getType(it) in forbiddenTypes }
        ) return null
        return Normalizer.normalize(value, Normalizer.Form.NFC).lowercase(Locale.ROOT)
            .replace(whitespace, " ").trim().takeIf { it.isNotEmpty() }
    }

    private fun text(node: JsonNode): String? = if (node.isString) node.asString() else null
    private fun decimal(node: JsonNode): BigDecimal? =
        if (node.isString || node.isNumber) node.asString().toBigDecimalOrNull() else null

    private val whitespace = Regex("[\\p{Z}\\s]+")
    private val forbiddenTypes = setOf(
        Character.CONTROL.toInt(), Character.FORMAT.toInt(), Character.SURROGATE.toInt(),
    )
    private val markTypes = setOf(
        Character.NON_SPACING_MARK.toInt(), Character.COMBINING_SPACING_MARK.toInt(),
        Character.ENCLOSING_MARK.toInt(),
    )
    private val reservedRoadWords = setOf(
        "дом", "д", "ул", "улица", "проспект", "переулок", "пер", "проезд", "шоссе",
        "бульвар", "бул", "набережная", "наб", "площадь", "пл", "аллея", "тупик", "тракт",
    )
    private val unsupportedTypes = setOf(
        "ул", "переулок", "пер.", "проезд", "пр.", "проспект", "пр-т", "шоссе",
        "бульвар", "бул.", "набережная", "наб.", "площадь", "пл.", "аллея", "тупик", "тракт",
    )
}
