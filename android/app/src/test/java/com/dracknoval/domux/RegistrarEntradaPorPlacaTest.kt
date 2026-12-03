package com.dracknoval.domux

import com.dracknoval.domux.data.ArrivalPerson
import com.dracknoval.domux.data.PlateLookup
import com.dracknoval.domux.data.RegisterArrivalRequest
import com.dracknoval.domux.data.VehicleMovementRequest
import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RegistrarEntradaPorPlacaTest {
    private val gson = Gson()

    @Test
    fun `la placa escrita queda en mayusculas, sin guiones y de 6 caracteres`() {
        assertEquals("ABC123", plateTyped("abc-123"))
        assertEquals("ABC123", plateTyped(" a b c 1 2 3 4 5"))
        assertEquals("ABC12D", plateTyped("abc12d"))
        assertEquals("", plateTyped("---"))
    }

    @Test
    fun `la busqueda empieza con el largo de una placa`() {
        assertEquals(6, VehiclesViewModel.PLATE_LENGTH)
        assertTrue(plateTyped("ABC12").length < VehiclesViewModel.PLATE_LENGTH)
        assertEquals(VehiclesViewModel.PLATE_LENGTH, plateTyped("ABC123").length)
    }

    @Test
    fun `una placa de residente trae el vehiculo y los residentes del apartamento`() {
        val json = """
            {"plate":"ABC123","kind":"residente",
             "vehicle":{"id":1,"plate":"ABC123","type":"carro","makeModel":"Mazda 3","year":2020,
                        "registeredOwner":"María","apartment":"Torre 1 · Apto 101","isInside":false},
             "drivers":[{"id":7,"name":"María Gómez"},{"id":8,"name":"Juan Gómez"}],
             "entry":null,"visitors":[],"known":null}
        """.trimIndent()
        val lookup = gson.fromJson(json, PlateLookup::class.java)
        assertEquals("residente", lookup.kind)
        assertEquals("Torre 1 · Apto 101", lookup.vehicle?.apartment)
        assertEquals(listOf("María Gómez", "Juan Gómez"), lookup.drivers.orEmpty().map { it.name })
        assertNull(lookup.entry)
    }

    @Test
    fun `una placa nueva o con campos vacios no rompe`() {
        val nueva = gson.fromJson("""{"plate":"ZZZ999","kind":"nueva"}""", PlateLookup::class.java)
        assertEquals("nueva", nueva.kind)
        assertTrue(nueva.drivers.orEmpty().isEmpty())
        assertTrue(nueva.visitors.orEmpty().isEmpty())
        assertNull(nueva.vehicle)
    }

    @Test
    fun `los visitantes esperando traen su estado y el telefono`() {
        val json = """
            {"plate":"XYZ789","kind":"visitante_esperando","vehicle":null,"drivers":[],"entry":null,"known":null,
             "visitors":[{"id":4,"visitorName":"Pedro Gómez","approvalStatus":"pendiente","residentName":"María",
                          "apartment":"Torre 1 · Apto 101","residentPhone":"3001234567","vehicleType":"moto",
                          "vehicleSpotId":null,"vehicleWithoutSpot":true}]}
        """.trimIndent()
        val visitor = gson.fromJson(json, PlateLookup::class.java).visitors.orEmpty().single()
        assertEquals("pendiente", visitor.approvalStatus)
        assertEquals("3001234567", visitor.residentPhone)
        assertEquals("moto", visitor.vehicleType)
        assertNull(visitor.vehicleSpotId)
        assertTrue(visitor.vehicleWithoutSpot)
    }

    @Test
    fun `varias personas viajan en una sola solicitud con el mismo vehiculo`() {
        val request = RegisterArrivalRequest(
            plate = "XYZ789", vehicleType = "carro", residentId = 3, spotId = 12,
            people = listOf(
                ArrivalPerson("Pedro Gómez", visitorDocument = "123", mediaConsent = true),
                ArrivalPerson("Ana Gómez", documentRefused = true)
            )
        )
        val sent = gson.toJsonTree(request).asJsonObject
        assertEquals("XYZ789", sent["plate"].asString)
        assertEquals(12, sent["spotId"].asInt)
        assertEquals(2, sent["people"].asJsonArray.size())
        assertEquals("visitante", sent["people"].asJsonArray[0].asJsonObject["type"].asString)
        assertTrue(sent["people"].asJsonArray[0].asJsonObject["mediaConsent"].asBoolean)
        assertTrue(sent["people"].asJsonArray[1].asJsonObject["documentRefused"].asBoolean)
    }

    @Test
    fun `el movimiento lleva quien conduce solo cuando se eligio`() {
        val sinConductor = gson.toJsonTree(VehicleMovementRequest("entrada")).asJsonObject
        assertTrue(!sinConductor.has("driverId"))
        val conConductor = gson.toJsonTree(VehicleMovementRequest("salida", driverId = 7)).asJsonObject
        assertNotNull(conConductor["driverId"])
        assertEquals(7, conConductor["driverId"].asInt)
    }
}
