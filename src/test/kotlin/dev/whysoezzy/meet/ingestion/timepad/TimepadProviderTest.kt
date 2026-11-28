package dev.whysoezzy.meet.ingestion.timepad

import com.sun.net.httpserver.HttpServer
import dev.whysoezzy.meet.config.TimepadProperties
import dev.whysoezzy.meet.ingestion.FetchContext
import dev.whysoezzy.meet.ingestion.ProviderFetchResult
import dev.whysoezzy.meet.ingestion.SavedEventReference
import org.junit.jupiter.api.Test
import org.junit.jupiter.api.extension.ExtendWith
import org.springframework.boot.test.system.CapturedOutput
import org.springframework.boot.test.system.OutputCaptureExtension
import tools.jackson.databind.ObjectMapper
import java.net.InetSocketAddress
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlin.test.assertContains
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

@ExtendWith(OutputCaptureExtension::class)
class TimepadProviderTest {
    @Test
    fun `saved refresh uses explicit query bounds to return historical and future observations`() {
        val historical = validEvent(4100).replace(
            "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
            "\"starts_at\": \"2026-01-10T19:00:00+03:00\"",
        )
        val future = validEvent(4200).replace(
            "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
            "\"starts_at\": \"2028-01-15T19:00:00+03:00\"",
        )
        val requests = mutableListOf<Map<String, List<String>>>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            val query = decodeQuery(exchange.requestURI.rawQuery)
            synchronized(requests) { requests += query }
            val events = if (query.containsKey("event_ids")) {
                if (query["starts_at_min"] == listOf("2026-01-09") &&
                    query["starts_at_max"] == listOf("2028-01-16")) {
                    listOf(historical, future)
                } else {
                    listOf(future)
                }
            } else emptyList()
            val body = """{"total":${events.size},"values":[${events.joinToString(",")}]}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val props = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                FetchContext(
                    Instant.parse("2026-12-31T21:00:00Z"),
                    listOf(
                        SavedEventReference("4100", Instant.parse("2026-01-10T16:00:00Z").toEpochMilli()),
                        SavedEventReference("4200", Instant.parse("2028-01-15T16:00:00Z").toEpochMilli()),
                    ),
                ),
            )
            assertTrue(result is ProviderFetchResult.Complete, "unexpected result: $result")
            assertEquals(setOf("4200"), result.accepted.map { it.sourceExternalId }.toSet())
            assertEquals(setOf("4100"), result.rejectedSavedExternalIds)
            assertEquals(2, result.observedCount)
            val captured = synchronized(requests) { requests.toList() }
            val discovery = captured.single { it.containsKey("category_ids") }
            val saved = captured.single { it.containsKey("event_ids") }
            assertEquals(listOf("2027-01-01"), discovery["starts_at_min"])
            assertEquals(listOf("2027-06-30"), discovery["starts_at_max"])
            assertEquals(listOf("2026-01-09"), saved["starts_at_min"])
            assertEquals(listOf("2028-01-16"), saved["starts_at_max"])
            assertEquals(listOf("4100,4200"), saved["event_ids"])
            assertEquals(listOf("2"), saved["limit"])
            assertEquals(
                listOf("location,categories,ends_at,access_status,registration_data,locale"),
                saved["fields"],
            )
            assertEquals(setOf("limit", "event_ids", "fields", "starts_at_min", "starts_at_max"), saved.keys)
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `saved refresh requests complete history with one date-only window shared by batches`() {
        val observed = Instant.parse("2026-12-31T21:00:00Z")
        val stored = listOf(
            SavedEventReference("4100", Instant.parse("2026-12-31T12:00:00Z").toEpochMilli()),
            SavedEventReference("4200", Instant.parse("2028-01-15T12:00:00Z").toEpochMilli()),
        )
        val requests = mutableListOf<Map<String, List<String>>>()
        val payload = """{"total":0,"values":[]}"""
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            val query = decodeQuery(exchange.requestURI.rawQuery)
            synchronized(requests) { requests += query }
            val body = payload.toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val props = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                FetchContext(observed, stored),
            )
            assertEquals(ProviderFetchResult.Incomplete("missing_saved_id"), result)
            val all = synchronized(requests) { requests.toList() }
            val discovery = all.single { it.containsKey("category_ids") }
            val saved = all.single { it.containsKey("event_ids") }
            assertEquals(listOf("2026-12-30"), saved["starts_at_min"])
            assertEquals(listOf("2028-01-16"), saved["starts_at_max"])
            assertEquals(listOf("4100,4200"), saved["event_ids"])
            assertEquals(listOf("2"), saved["limit"])
            assertEquals(
                listOf("location,categories,ends_at,access_status,registration_data,locale"),
                saved["fields"],
            )
            assertEquals(setOf("limit", "event_ids", "fields", "starts_at_min", "starts_at_max"), saved.keys)
            assertEquals(listOf("452"), discovery["category_ids"])
            assertEquals(listOf("379"), discovery["category_ids_exclude"])
            assertEquals(listOf("2027-01-01"), discovery["starts_at_min"])
            assertEquals(listOf("2027-06-30"), discovery["starts_at_max"])
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `in-envelope saved reschedule is refreshed even when old start is outside discovery`() {
        val moved = validEvent(5100).replace(
            "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
            "\"starts_at\": \"2027-05-02T19:00:00+03:00\"",
        )
        val requested = AtomicReference<Map<String, List<String>>>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            val query = decodeQuery(exchange.requestURI.rawQuery)
            val events = if (query.containsKey("event_ids")) {
                requested.set(query)
                listOf(moved)
            } else emptyList()
            val body = """{"total":${events.size},"values":[${events.joinToString(",")}]}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val props = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                FetchContext(
                    Instant.parse("2026-10-21T10:00:00Z"),
                    listOf(SavedEventReference("5100", Instant.parse("2027-05-01T16:00:00Z").toEpochMilli())),
                ),
            )
            val complete = result as ProviderFetchResult.Complete
            assertEquals(1, complete.observedCount)
            assertEquals(1, complete.accepted.size)
            assertEquals(Instant.parse("2027-05-02T16:00:00Z").toEpochMilli(), complete.accepted.single().startsAtEpochMs)
            assertEquals(listOf("2026-10-20"), requested.get()["starts_at_min"])
            assertEquals(listOf("2027-05-02"), requested.get()["starts_at_max"])
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `backward in-envelope saved reschedule is refreshed`() {
        val moved = validEvent(5150).replace(
            "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
            "\"starts_at\": \"2027-05-14T19:00:00+03:00\"",
        )
        val result = fetchResponses(
            listOf("""{"total":0,"values":[]}""", """{"total":1,"values":[$moved]}"""),
            savedIds = listOf("5150"),
            savedTimes = listOf(Instant.parse("2027-05-15T16:00:00Z").toEpochMilli()),
        )
        val complete = result as ProviderFetchResult.Complete
        assertEquals(1, complete.accepted.size)
        assertEquals(Instant.parse("2027-05-14T16:00:00Z").toEpochMilli(), complete.accepted.single().startsAtEpochMs)
    }

    @Test
    fun `reschedules beyond either client window edge fail complete snapshot closed`() {
        for (movedStart in listOf("2026-10-19T12:00:00+03:00", "2027-04-21T12:00:00+03:00")) {
            val query = AtomicReference<Map<String, List<String>>>()
            val moved = validEvent(5200).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"$movedStart\"",
            )
            val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
            server.createContext("/events.json") { exchange ->
                val params = decodeQuery(exchange.requestURI.rawQuery)
                val isSaved = params.containsKey("event_ids")
                if (isSaved) query.set(params)
                val inWindow = if (isSaved) {
                    val lower = LocalDate.parse(params.getValue("starts_at_min").single())
                    val upper = LocalDate.parse(params.getValue("starts_at_max").single())
                    val movedDate = OffsetDateTime.parse(movedStart).toLocalDate()
                    movedDate in lower..upper
                } else {
                    false
                }
                val events = if (isSaved) {
                    if (inWindow) listOf(moved) else emptyList()
                } else {
                    listOf(validEvent(5201))
                }
                val body = """{"total":${events.size},"values":[${events.joinToString(",")}]}""".toByteArray()
                exchange.responseHeaders.add("Content-Type", "application/json")
                exchange.sendResponseHeaders(200, body.size.toLong())
                exchange.responseBody.use { it.write(body) }
            }
            server.start()
            try {
                val props = TimepadProperties().apply {
                    baseUrl = "http://127.0.0.1:${server.address.port}"
                    assetBaseUrl = "https://assets.example"
                }
                val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                    FetchContext(
                        Instant.parse("2026-10-21T10:00:00Z"),
                        listOf(SavedEventReference("5200", Instant.parse("2026-12-15T16:00:00Z").toEpochMilli())),
                    ),
                )
                assertEquals(ProviderFetchResult.Incomplete("missing_saved_id"), result)
                assertEquals(listOf("2026-10-20"), query.get()["starts_at_min"])
                assertEquals(listOf("2027-04-20"), query.get()["starts_at_max"])
            } finally {
                server.stop(0)
            }
        }
    }

    @Test
    fun `saved date window handles Moscow offsets leap day and non-2026 clocks`() {
        val dates = listOf(
            listOf(Instant.parse("2028-03-01T00:00:00Z"), "2028-02-28", "2028-08-29"),
            listOf(Instant.parse("2031-01-01T00:00:00Z"), "2030-12-31", "2031-07-01"),
        )
        dates.forEachIndexed { index, case ->
            val observed = case[0] as Instant
            val lowerBound = case[1] as String
            val upperBound = case[2] as String
            val storedYear = if (index == 0) 2028 else 2031
            val requested = AtomicReference<Map<String, List<String>>>()
            val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
            server.createContext("/events.json") { exchange ->
                val query = decodeQuery(exchange.requestURI.rawQuery)
                if (query.containsKey("event_ids")) requested.set(query)
                val body = """{"total":0,"values":[]}""".toByteArray()
                exchange.responseHeaders.add("Content-Type", "application/json")
                exchange.sendResponseHeaders(200, body.size.toLong())
                exchange.responseBody.use { it.write(body) }
            }
            server.start()
            try {
                val props = TimepadProperties().apply {
                    baseUrl = "http://127.0.0.1:${server.address.port}"
                    assetBaseUrl = "https://assets.example"
                }
                val storedLocal = if (index == 0) {
                    ZonedDateTime.of(2028, 2, 29, 23, 30, 0, 0, ZoneId.of("Europe/Moscow"))
                } else {
                    ZonedDateTime.of(storedYear, 1, 1, 0, 30, 0, 0, ZoneId.of("Europe/Moscow"))
                }
                val stored = SavedEventReference("500$index", storedLocal.toInstant().toEpochMilli())
                TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                    FetchContext(observed, listOf(stored)),
                )
                val query = requested.get()
                assertEquals(listOf(lowerBound), query["starts_at_min"])
                assertEquals(listOf(upperBound), query["starts_at_max"])
                assertEquals(setOf("limit", "event_ids", "fields", "starts_at_min", "starts_at_max"), query.keys)
            } finally {
                server.stop(0)
            }
        }
    }

    @Test
    fun `unrepresentable saved window fails before any HTTP request`() {
        val calls = AtomicInteger()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            calls.incrementAndGet()
            exchange.sendResponseHeaders(200, 0)
            exchange.close()
        }
        server.start()
        try {
            val props = TimepadProperties().apply { baseUrl = "http://127.0.0.1:${server.address.port}" }
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                FetchContext(Instant.MAX, listOf(SavedEventReference("1", Long.MIN_VALUE))),
            )
            assertEquals(ProviderFetchResult.Incomplete("saved_date_window"), result)
            assertEquals(0, calls.get())
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `locally representable extreme stored epochs are serialized without provider-domain clamps`() {
        val queries = mutableListOf<Map<String, List<String>>>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            val query = decodeQuery(exchange.requestURI.rawQuery)
            if (query.containsKey("event_ids")) synchronized(queries) { queries += query }
            val body = """{"total":0,"values":[]}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(if (query.containsKey("event_ids")) 400 else 200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val props = TimepadProperties().apply { baseUrl = "http://127.0.0.1:${server.address.port}" }
            val context = FetchContext(
                Instant.parse("2026-10-21T10:00:00Z"),
                listOf(
                    SavedEventReference("1", Long.MIN_VALUE),
                    SavedEventReference("2", Long.MAX_VALUE),
                ),
            )
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(context)
            assertEquals(ProviderFetchResult.Incomplete("provider_failure"), result)
            val query = synchronized(queries) { queries.single() }
            val expectedMin = Instant.ofEpochMilli(Long.MIN_VALUE).atZone(ZoneId.of("Europe/Moscow"))
                .toLocalDate().minusDays(1).toString()
            val expectedMax = Instant.ofEpochMilli(Long.MAX_VALUE).atZone(ZoneId.of("Europe/Moscow"))
                .toLocalDate().plusDays(1).toString()
            assertEquals(listOf(expectedMin), query["starts_at_min"])
            assertEquals(listOf(expectedMax), query["starts_at_max"])
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `saved batches preserve all IDs and reuse exact window through the 500 ID budget`() {
        for (count in listOf(100, 101, 500)) {
            val requests = mutableListOf<Map<String, List<String>>>()
            val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
            server.createContext("/events.json") { exchange ->
                val query = decodeQuery(exchange.requestURI.rawQuery)
                val events = if (query.containsKey("event_ids")) {
                    synchronized(requests) { requests += query }
                    query.getValue("event_ids").single().split(",").map { validEvent(it.toInt()) }
                } else emptyList()
                val body = """{"total":${events.size},"values":[${events.joinToString(",")}]}""".toByteArray()
                exchange.responseHeaders.add("Content-Type", "application/json")
                exchange.sendResponseHeaders(200, body.size.toLong())
                exchange.responseBody.use { it.write(body) }
            }
            server.start()
            try {
                val props = TimepadProperties().apply {
                    baseUrl = "http://127.0.0.1:${server.address.port}"
                    assetBaseUrl = "https://assets.example"
                }
                val saved = (1..count).map {
                    SavedEventReference(it.toString(), Instant.parse("2026-12-15T16:00:00Z").toEpochMilli())
                }
                val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                    FetchContext(Instant.parse("2026-10-21T10:00:00Z"), saved),
                )
                assertTrue(result is ProviderFetchResult.Complete, "count=$count result=$result")
                assertEquals(count, result.accepted.size)
                val batches = synchronized(requests) { requests.toList() }
                assertEquals((count + 99) / 100, batches.size)
                assertEquals(count, batches.sumOf { it.getValue("event_ids").single().split(",").size })
                assertTrue(batches.all { it["starts_at_min"] == listOf("2026-10-20") })
                assertTrue(batches.all { it["starts_at_max"] == listOf("2027-04-20") })
                assertTrue(batches.all { it.keys == setOf(
                    "limit", "event_ids", "fields", "starts_at_min", "starts_at_max",
                ) })
            } finally {
                server.stop(0)
            }
        }
    }

    @Test
    fun `saved response at both computed window boundaries is observed with exact query bounds`() {
        val stored = Instant.parse("2026-12-15T16:00:00Z").toEpochMilli()
        val cases = listOf(
            "2026-10-20T12:00:00+03:00" to false,
            "2027-04-20T12:00:00+03:00" to true,
        )
        for ((boundary, accepted) in cases) {
            val id = if (accepted) 5301 else 5300
            val event = validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"$boundary\"",
            )
            val requests = mutableListOf<Map<String, List<String>>>()
            val fetched = fetchResponses(
                listOf("""{"total":0,"values":[]}""", """{"total":1,"values":[$event]}"""),
                savedIds = listOf(id.toString()),
                savedTimes = listOf(stored),
                onRequest = { requests += it },
            )
            val result = fetched as? ProviderFetchResult.Complete
                ?: error("boundary $boundary was not a complete observation: $fetched")
            assertEquals(1, result.observedCount, "boundary $boundary")
            assertEquals(
                if (accepted) setOf(id.toString()) else emptySet(),
                result.accepted.map { it.sourceExternalId }.toSet(),
                "accepted IDs at $boundary",
            )
            assertEquals(
                if (accepted) emptySet() else setOf(id.toString()),
                result.rejectedSavedExternalIds,
                "rejected saved IDs at $boundary",
            )
            val savedRequest = requests.single { it.containsKey("event_ids") }
            assertEquals(listOf("2026-10-20"), savedRequest["starts_at_min"])
            assertEquals(listOf("2027-04-20"), savedRequest["starts_at_max"])
        }
    }

    @Test
    fun `duplicate saved inputs remain explicit in request and duplicate or unexpected responses fail closed`() {
        val event = validEvent(5400)
        val duplicateResult = fetchResponses(
            listOf(
                """{"total":0,"values":[]}""",
                """{"total":2,"values":[$event,$event]}""",
            ),
            savedIds = listOf("5400", "5400"),
        )
        assertEquals(ProviderFetchResult.Incomplete("saved_id_conflict"), duplicateResult)

        val unexpected = validEvent(5401)
        assertEquals(
            ProviderFetchResult.Incomplete("saved_id_conflict"),
            fetchResponses(
                listOf("""{"total":0,"values":[]}""", """{"total":1,"values":[$unexpected]}"""),
                savedIds = listOf("5400"),
            ),
        )
        val nonpositive = validEvent(0)
        assertEquals(
            ProviderFetchResult.Incomplete("saved_id_conflict"),
            fetchResponses(
                listOf("""{"total":0,"values":[]}""", """{"total":1,"values":[$nonpositive]}"""),
                savedIds = listOf("5400"),
            ),
        )
    }

    @Test
    fun `saved response missing envelope fields and invalid JSON fail closed`() {
        val cases = listOf(
            """{"values":[${validEvent(5500)}]}""" to "missing_saved_id",
            """{"total":1}""" to "missing_saved_values",
            """not-json""" to "provider_failure",
        )
        cases.forEach { (savedPayload, reason) ->
            assertEquals(
                ProviderFetchResult.Incomplete(reason),
                fetchResponses(listOf("""{"total":0,"values":[]}""", savedPayload), savedIds = listOf("5500")),
            )
        }
    }

    @Test
    fun `saved event without end retains existing start-time rejection policy`() {
        val noEnd = validEvent(5550).replace(
            "\"starts_at\": \"2026-12-15T19:00:00+03:00\",",
            "\"starts_at\": \"2026-10-20T12:00:00+03:00\",",
        )
        val result = fetchResponses(
            listOf("""{"total":0,"values":[]}""", """{"total":1,"values":[$noEnd]}"""),
            savedIds = listOf("5550"),
        ) as ProviderFetchResult.Complete
        assertTrue(result.accepted.isEmpty())
        assertEquals(setOf("5550"), result.rejectedSavedExternalIds)
        assertEquals(1, result.observedCount)
    }

    @Test
    fun `failure in later saved batch discards earlier batch observations`() {
        val ids = (1..101).map(Int::toString)
        val firstBatch = (1..100).joinToString(",") { validEvent(it) }
        val result = fetchResponses(
            listOf(
                """{"total":0,"values":[]}""",
                """{"total":100,"values":[$firstBatch]}""",
                """{"total":0,"values":[]}""",
            ),
            savedIds = ids,
        )
        assertEquals(ProviderFetchResult.Incomplete("missing_saved_id"), result)
    }

    @Test
    fun `empty saved context sends only the discovery request`() {
        val requests = AtomicInteger()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            requests.incrementAndGet()
            val body = """{"total":0,"values":[]}""".toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val props = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            val result = TimepadProvider(props, TimepadHttpClient(props, ObjectMapper())).fetch(
                FetchContext(Instant.parse("2026-10-21T10:00:00Z"), emptyList()),
            )
            assertEquals(ProviderFetchResult.Complete(emptyList(), emptySet(), 0), result)
            assertEquals(1, requests.get())
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `maps representative Timepad payload without changing source semantics`() {
        val payload =
            """
            {
              "total": 1,
              "values": [{
                "id": 4242,
                "name": "Kotlin Backend Meetup",
                "locale": "ru",
                "access_status": "public",
                "registration_data": {"is_registration_open": true},
                "starts_at": "2026-12-15T19:00:00+0300",
                "ends_at": "2026-12-15T22:00:00+03:00",
                "url": "https://timepad.ru/event/4242/",
                "location": {
                  "city": "Москва",
                  "address": "Тестовая улица, 1",
                  "coordinates": ["55.75", "37.61"]
                },
                "categories": [{"id": 452, "name": "ИТ и интернет"}]
              }]
            }
            """.trimIndent()
        val requestQuery = AtomicReference<String>()
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/events.json") { exchange ->
            requestQuery.set(exchange.requestURI.rawQuery)
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, payload.toByteArray().size.toLong())
            exchange.responseBody.use { it.write(payload.toByteArray()) }
        }
        server.start()

        try {
            val properties = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            val transport = TimepadHttpClient(properties, ObjectMapper())
            val response = TimepadProvider(properties, transport).fetch(
                FetchContext(Instant.parse("2026-10-21T21:00:00Z"), emptyList()),
            ) as ProviderFetchResult.Complete
            val event = response.accepted.single()

            assertEquals("4242", event.sourceExternalId)
            assertEquals("Kotlin Backend Meetup", event.title)
            assertContains(event.description, "Тема: IT")
            assertContains(event.description, "Тестовая улица, 1")
            assertEquals("https://assets.example/timepad-assets/v1/it.png", event.imageUrl)
            assertEquals(
                OffsetDateTime.parse("2026-12-15T19:00:00+03:00").toInstant().toEpochMilli(),
                event.startsAtEpochMs,
            )
            assertEquals(
                OffsetDateTime.parse("2026-12-15T22:00:00+03:00").toInstant().toEpochMilli(),
                event.endsAtEpochMs,
            )
            assertEquals("Тестовая улица, 1", event.address)
            assertEquals(55.75, event.latitude)
            assertEquals(37.61, event.longitude)
            assertEquals(setOf("ИТ и интернет"), event.topicKeywords)
            assertFalse(event.isOnline)
            assertContains(requestQuery.get(), "ends_at")
            val query = URLDecoder.decode(requestQuery.get(), StandardCharsets.UTF_8)
            assertFalse(query.contains("cities="))
            assertFalse(decodeQuery(requestQuery.get()).containsKey("event_ids"))
            assertContains(query, "category_ids=452")
            assertContains(query, "category_ids_exclude=379")
            assertContains(query, "limit=100")
            assertContains(query, "skip=0")
            assertContains(query, "sort=+starts_at")
            assertContains(query, "fields=location,categories,ends_at,access_status,registration_data,locale")
            assertContains(query, "starts_at_min=2026-10-22")
            assertContains(query, "starts_at_max=2027-04-20")
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `maps only exact online venue markers to owned zero-point online events`() {
        val base = validEvent(4242)
        val onlineAddress = base
            .replace(
                "\"city\": \"Москва\", \"address\": \"Тестовая улица, 1\"",
                "\"city\": \"Казань\", \"address\": \" online \", \"coordinates\": [55.75, 37.61]",
            )
        val onlineCity = validEvent(4243)
            .replace(
                "\"city\": \"Москва\", \"address\": \"Тестовая улица, 1\"",
                "\"city\": \"ОНЛАЙН\", \"address\": \"provider prose must not escape\", \"coordinates\": [55.75, 37.61]",
            )
        val onlineFromAddress = listOf(onlineAddress, onlineCity).mapIndexed { index, event ->
            val id = 4242 + index
            val mappedEvent = event.replace("\"id\": 4242", "\"id\": $id")
            val result = fetchDiscovery("""{"total":1,"values":[$mappedEvent]}""")
            assertTrue(result is ProviderFetchResult.Complete, "unexpected result for $event: $result")
            val mapped = result.accepted.single()
            assertEquals("Онлайн", mapped.address)
            assertEquals(0.0, mapped.latitude)
            assertEquals(0.0, mapped.longitude)
            assertTrue(mapped.isOnline)
            assertContains(mapped.description, "Формат: Онлайн. ")
            assertContains(mapped.description, "Место: Онлайн.")
            assertFalse(mapped.description.contains("provider prose"))
            mapped
        }
        assertEquals(listOf("4242", "4243"), onlineFromAddress.map { it.sourceExternalId })

        val nearMatch = base.replace(
            "\"city\": \"Москва\", \"address\": \"Тестовая улица, 1\"",
            "\"city\": \"Тверь\", \"address\": \"Online courses, floor 2\"",
        )
        val rejected = fetchDiscovery("""{"total":1,"values":[$nearMatch]}""") as ProviderFetchResult.Complete
        assertTrue(rejected.accepted.isEmpty())
        val savedRejected = fetchDiscovery(
            """{"total":1,"values":[${nearMatch.replace("\"id\": 4242", "\"id\": 4244")}]}""",
            savedIds = listOf("4244"),
        ) as ProviderFetchResult.Complete
        assertTrue(savedRejected.accepted.isEmpty())
        assertEquals(setOf("4244"), savedRejected.rejectedSavedExternalIds)
    }

    @Test
    fun `online city and address retain the full shared eligibility policy`() {
        val onlineAccepted = listOf(
            withOnlineVenue(validEvent(4300), OnlineMarkerField.CITY),
            withOnlineVenue(validEvent(4301), OnlineMarkerField.ADDRESS),
        )
        val accepted = fetchDiscovery(
            """{"total":2,"values":[${onlineAccepted.joinToString(",")}]}""",
        ) as ProviderFetchResult.Complete
        assertEquals(setOf("4300", "4301"), accepted.accepted.map { it.sourceExternalId }.toSet())
        assertTrue(accepted.rejectedSavedExternalIds.isEmpty())
        accepted.accepted.forEach { assertTrue(it.isOnline) }

        val invalidCases: List<Pair<String, (Int) -> String>> = listOf(
            "non-IT topic" to { id -> validEvent(id).replace("Kotlin backend", "Product manager meetup") },
            "child audience" to { id -> validEvent(id).replace("Kotlin backend", "Kotlin for children") },
            "non-Russian locale" to { id -> validEvent(id).replace("\"locale\": \"ru\"", "\"locale\": \"en\"") },
            "private event" to { id ->
                validEvent(id).replace("\"access_status\": \"public\"", "\"access_status\": \"private\"")
            },
            "closed registration" to { id -> validEvent(id).replace(
                "\"is_registration_open\": true", "\"is_registration_open\": false",
            ) },
            "unsafe registration URL" to { id ->
                validEvent(id).replace("https://timepad.ru/", "https://example.com/")
            },
            "malformed start" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"not-a-time\"",
            ) },
            "malformed end" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\", \"ends_at\": \"not-a-time\"",
            ) },
            "end before start" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\", \"ends_at\": \"2026-12-15T18:00:00+03:00\"",
            ) },
            "ended event" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2026-10-20T12:00:00+03:00\", \"ends_at\": \"2026-10-20T13:00:00+03:00\"",
            ) },
            "too-early new event" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2026-10-21T13:00:00+03:00\", \"ends_at\": \"2026-10-21T14:00:00+03:00\"",
            ) },
            "too-far-future new event" to { id -> validEvent(id).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2027-04-20T19:00:00+03:00\"",
            ) },
        )
        val onlineInvalid = invalidCases.flatMapIndexed { caseIndex, (reason, mutate) ->
            listOf(OnlineMarkerField.CITY, OnlineMarkerField.ADDRESS).mapIndexed { index, field ->
                val id = 4400 + caseIndex * 2 + index
                val event = mutate(id)
                val expectedHost = if (reason == "unsafe registration URL") "example.com" else "timepad.ru"
                assertContains(event, "\"id\": $id,")
                assertContains(event, "https://$expectedHost/event/$id/")
                withOnlineVenue(event, field)
            }
        }
        val savedOngoing = withOnlineVenue(
            validEvent(4500).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2026-10-20T12:00:00+03:00\", \"ends_at\": \"2026-10-21T14:00:00+03:00\"",
            ),
            OnlineMarkerField.CITY,
        )
        val savedBeyondDiscoveryWindow = withOnlineVenue(
            validEvent(4501).replace(
                "\"starts_at\": \"2026-12-15T19:00:00+03:00\"",
                "\"starts_at\": \"2027-04-20T19:00:00+03:00\"",
            ),
            OnlineMarkerField.ADDRESS,
        )
        val allEvents = onlineInvalid + savedOngoing + savedBeyondDiscoveryWindow
        val payload = """{"total":${allEvents.size},"values":[${allEvents.joinToString(",")}]}"""
        val discovery = fetchDiscovery(payload) as ProviderFetchResult.Complete
        assertTrue(discovery.accepted.isEmpty())

        val newEventWindowCases = setOf("too-early new event", "too-far-future new event")
        val savedIds = invalidCases.flatMapIndexed { caseIndex, (reason, _) ->
            if (reason in newEventWindowCases) {
                emptyList()
            } else {
                listOf((4400 + caseIndex * 2).toString(), (4401 + caseIndex * 2).toString())
            }
        } + listOf("4500", "4501")
        val savedRejectedEvents = invalidCases.flatMapIndexed { caseIndex, (reason, _) ->
            if (reason in newEventWindowCases) emptyList() else onlineInvalid.slice(caseIndex * 2..caseIndex * 2 + 1)
        }
        val savedPayloadEvents = savedRejectedEvents + savedOngoing + savedBeyondDiscoveryWindow
        val savedPayload =
            """{"total":${savedPayloadEvents.size},"values":[${savedPayloadEvents.joinToString(",")}]}"""
        val savedRefresh = fetchResponses(listOf(payload, savedPayload), savedIds) as ProviderFetchResult.Complete
        assertEquals(setOf("4500", "4501"), savedRefresh.accepted.map { it.sourceExternalId }.toSet())
        assertEquals(savedIds.toSet() - setOf("4500", "4501"), savedRefresh.rejectedSavedExternalIds)
    }

    @Test
    fun `adult professional IT scope is enforced independently of discovery filters`() {
        val event = validEvent(4242)
        val rejected = listOf(
            event.replace("Kotlin backend", "Figma UX meetup"),
            event.replace("Kotlin backend", "Product manager meetup"),
            event.replace("Kotlin backend", "Kotlin for children"),
            event.replace("Kotlin backend", "Kotlin для школьников"),
            event.replace("Kotlin backend", "Kotlin для школьника"),
            event.replace("Kotlin backend", "Школьный хакатон по Kotlin"),
            event.replace("Kotlin backend", "Дошкольная разработка на Kotlin"),
            event.replace("Kotlin backend", "Kotlin подростковый клуб"),
            event.replace("Kotlin backend", "Python детям"),
            event.replace("Kotlin backend", "Python for high school students"),
            event.replace("Kotlin backend", "Python for high schoolers"),
            event.replace("Kotlin backend", "Python for your child"),
            event.replace("Kotlin backend", "Children’s Python Camp"),
            event.replace("Kotlin backend", "Children’s Python Meetup"),
            event.replace("Kotlin backend", "Python: children learn to code"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"children learn to code\"}]"),
            event.replace("Kotlin backend", "Python ages 16–18"),
            event.replace("Kotlin backend", "Python ages 8–18"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"children’s Python meetup\"}]"),
            event.replace("Kotlin backend", "Children's Python Camp"),
            event.replace("Kotlin backend", "Python для малышей"),
            event.replace("Kotlin backend", "Python для юных программистов 8–14 лет"),
            event.replace("Kotlin backend", "Python ages 8–14"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"ages 8–14\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"children’s coding workshop\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"для малышей\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"high schoolers\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"for your child\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"high school students\"}]"),
            event.replace("Kotlin backend", "Kotlin для учеников средней школы"),
            event.replace("Kotlin backend", "Kotlin для учащихся школы"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"Python детям\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"name\":\"учеников средней школы\"}]"),
            event.replace("\"categories\": []", "\"categories\": [{\"id\":379,\"name\":\"Other\"}]"),
        )
        rejected.forEach { value ->
            val result = fetchDiscovery("""{"total":1,"values":[$value]}""") as ProviderFetchResult.Complete
            assertTrue(result.accepted.isEmpty())
            val saved = fetchDiscovery(
                """{"total":1,"values":[$value]}""", listOf("4242"),
            ) as ProviderFetchResult.Complete
            assertTrue(saved.accepted.isEmpty())
            assertEquals(setOf("4242"), saved.rejectedSavedExternalIds)
        }
        // A professional event need not carry an explicit organizer age label.
        val result = fetchDiscovery("""{"total":1,"values":[$event]}""") as ProviderFetchResult.Complete
        assertEquals(1, result.accepted.size)
        for (title in listOf(
            "Kotlin child process management", "Frontend: React children props",
            "Python concurrency for child processes",
            "Python ages 18–25",
        )) {
            val technical = event.replace("Kotlin backend", title)
            for (savedIds in listOf(emptyList(), listOf("4242"))) {
                val accepted = fetchDiscovery(
                    """{"total":1,"values":[$technical]}""", savedIds,
                ) as ProviderFetchResult.Complete
                assertEquals(1, accepted.accepted.size)
                assertTrue(accepted.rejectedSavedExternalIds.isEmpty())
            }
        }
    }

    @Test
    fun `rejects truncated final discovery page and nonempty zero-total envelope`() {
        val event = validEvent(4242)
        val responses = listOf(
            """{"total":2,"values":[$event]}""",
            """{"total":0,"values":[$event]}""",
        )

        responses.forEach { payload ->
            assertEquals(
                ProviderFetchResult.Incomplete("short_page"),
                fetchDiscovery(payload),
            )
        }
    }

    @Test
    fun `global discovery still fails closed above the fixed event budget`() {
        assertEquals(
            ProviderFetchResult.Incomplete("discovery_budget"),
            fetchDiscovery("""{"total":501,"values":[]}"""),
        )
        assertEquals(
            ProviderFetchResult.Incomplete("discovery_budget"),
            fetchDiscovery("""{"total":101,"values":[${(1..101).joinToString(",") { validEvent(it) }}]}"""),
        )
    }

    @Test
    fun `zero and saved snapshots remain complete while malformed and changing snapshots fail closed`() {
        assertEquals(
            ProviderFetchResult.Complete(emptyList(), emptySet(), 0),
            fetchDiscovery("""{"total":0,"values":[]}"""),
        )
        val event = validEvent(4242)
        val saved = fetchDiscovery(
            """{"total":1,"values":[$event]}""", savedIds = listOf("4242"),
        ) as ProviderFetchResult.Complete
        assertEquals(1, saved.accepted.size)
        assertTrue(saved.rejectedSavedExternalIds.isEmpty())

        val firstPage = """{"total":101,"values":[${(1..100).joinToString(",") { validEvent(it) }}]}"""
        assertEquals(
            ProviderFetchResult.Incomplete("changing_total"),
            fetchResponses(listOf(firstPage, """{"total":102,"values":[]}""")),
        )
        val changedSaved = event.replace("Kotlin backend", "Python backend")
        assertEquals(
            ProviderFetchResult.Incomplete("changing_saved_observation"),
            fetchResponses(
                listOf(
                    """{"total":1,"values":[$event]}""",
                    """{"total":1,"values":[$changedSaved]}""",
                ),
                savedIds = listOf("4242"),
            ),
        )
        assertTrue(fetchDiscovery("""{"total":1,"values":"malformed"}""") is ProviderFetchResult.Incomplete)
    }

    private fun fetchDiscovery(payload: String, savedIds: List<String> = emptyList()): ProviderFetchResult {
        return fetchResponses(listOf(payload), savedIds)
    }

    private fun fetchResponses(
        payloads: List<String>,
        savedIds: List<String> = emptyList(),
        savedTimes: List<Long> = savedIds.map { Instant.parse("2026-12-15T16:00:00Z").toEpochMilli() },
        onRequest: (Map<String, List<String>>) -> Unit = {},
    ): ProviderFetchResult {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        val requestIndex = AtomicInteger()
        server.createContext("/events.json") { exchange ->
            onRequest(decodeQuery(exchange.requestURI.rawQuery))
            val index = requestIndex.getAndIncrement().coerceAtMost(payloads.lastIndex)
            val body = payloads[index].toByteArray()
            exchange.responseHeaders.add("Content-Type", "application/json")
            exchange.sendResponseHeaders(200, body.size.toLong())
            exchange.responseBody.use { it.write(body) }
        }
        server.start()
        try {
            val properties = TimepadProperties().apply {
                baseUrl = "http://127.0.0.1:${server.address.port}"
                assetBaseUrl = "https://assets.example"
            }
            return TimepadProvider(properties, TimepadHttpClient(properties, ObjectMapper())).fetch(
                FetchContext(
                    Instant.parse("2026-10-21T10:00:00Z"),
                    savedIds.zip(savedTimes).map { (id, time) -> SavedEventReference(id, time) },
                ),
            )
        } finally {
            server.stop(0)
        }
    }

    private fun validEvent(id: Int) = """
        {
          "id": $id,
          "name": "Kotlin backend",
          "locale": "ru",
          "access_status": "public",
          "registration_data": {"is_registration_open": true},
          "starts_at": "2026-12-15T19:00:00+03:00",
          "url": "https://timepad.ru/event/$id/",
          "location": {"city": "Москва", "address": "Тестовая улица, 1"},
          "categories": []
        }
    """.trimIndent()

    private fun decodeQuery(rawQuery: String): Map<String, List<String>> =
        rawQuery.split("&").map { part ->
            val (key, value) = part.split("=", limit = 2)
            URLDecoder.decode(key, StandardCharsets.UTF_8) to
                URLDecoder.decode(value, StandardCharsets.UTF_8)
        }.groupBy({ it.first }, { it.second })

    private fun withOnlineVenue(event: String, field: OnlineMarkerField): String =
        when (field) {
            OnlineMarkerField.CITY -> event.replace(
                "\"city\": \"Москва\"",
                "\"city\": \"Онлайн\"",
            )
            OnlineMarkerField.ADDRESS -> event.replace(
                "\"address\": \"Тестовая улица, 1\"",
                "\"address\": \" online \", \"coordinates\": [55.75, 37.61]",
            )
        }

    private enum class OnlineMarkerField { CITY, ADDRESS }

}
