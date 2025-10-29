(define (domain campus-logistics)
  (:requirements :strips :typing)
  
  (:types
    package truck airplane location city - object
  )
  
  (:predicates
    (package ?p)
    (truck ?t)
    (airplane ?a)
    (city ?c)
    (in-city ?l - location ?c - city)
    (airport ?l - location)
    (at ?obj - object ?l - location)
    (in ?p - package ?v - object)
  )

  ;; ===============================
  ;; Transporte terrestre (caminhão)
  ;; ===============================

  ;; Carregar pacote em caminhão
  (:action load-truck
    :parameters (?p - package ?t - truck ?l - location)
    :precondition (and 
      (package ?p)
      (truck ?t)
      (at ?p ?l)
      (at ?t ?l)
    )
    :effect (and 
      (not (at ?p ?l))
      (in ?p ?t)
    )
  )
  
  ;; Descarregar pacote de caminhão
  (:action unload-truck
    :parameters (?p - package ?t - truck ?l - location)
    :precondition (and 
      (package ?p)
      (truck ?t)
      (in ?p ?t)
      (at ?t ?l)
    )
    :effect (and 
      (not (in ?p ?t))
      (at ?p ?l)
    )
  )
  
  ;; Dirigir caminhão entre locais da mesma cidade
  (:action drive-truck
    :parameters (?t - truck ?from - location ?to - location)
    :precondition (and 
        (truck ?t)
        (loc ?from)
        (loc ?to)
        (at ?t ?from)
    )
    :effect (and 
        (not (at ?t ?from))
        (at ?t ?to)
    )
   )


  ;; ===============================
  ;; Transporte aéreo (avião)
  ;; ===============================

  ;; Carregar pacote em avião
  (:action load-airplane
    :parameters (?p - package ?a - airplane ?l - location)
    :precondition (and 
      (package ?p)
      (airplane ?a)
      (airport ?l)
      (at ?p ?l)
      (at ?a ?l)
    )
    :effect (and 
      (not (at ?p ?l))
      (in ?p ?a)
    )
  )
  
  ;; Descarregar pacote de avião
  (:action unload-airplane
    :parameters (?p - package ?a - airplane ?l - location)
    :precondition (and 
      (package ?p)
      (airplane ?a)
      (airport ?l)
      (in ?p ?a)
      (at ?a ?l)
    )
    :effect (and 
      (not (in ?p ?a))
      (at ?p ?l)
    )
  )
  
  ;; Voar avião entre aeroportos
  (:action fly-airplane
    :parameters (?a - airplane ?from - location ?to - location)
    :precondition (and 
      (airplane ?a)
      (airport ?from)
      (airport ?to)
      (at ?a ?from)
    )
    :effect (and 
      (not (at ?a ?from))
      (at ?a ?to)
    )
  )

  ;; ======================================
  ;; Transferências intermodais (caminhão ↔ avião)
  ;; ======================================

  ;; Transferir pacote de caminhão para avião
  (:action transfer-truck-to-airplane
    :parameters (?p - package ?t - truck ?a - airplane ?l - location)
    :precondition (and
      (package ?p)
      (truck ?t)
      (airplane ?a)
      (airport ?l)
      (at ?t ?l)
      (at ?a ?l)
      (in ?p ?t)
    )
    :effect (and
      (not (in ?p ?t))
      (in ?p ?a)
    )
  )

  ;; Transferir pacote de avião para caminhão
  (:action transfer-airplane-to-truck
    :parameters (?p - package ?a - airplane ?t - truck ?l - location)
    :precondition (and
      (package ?p)
      (truck ?t)
      (airplane ?a)
      (airport ?l)
      (at ?t ?l)
      (at ?a ?l)
      (in ?p ?a)
    )
    :effect (and
      (not (in ?p ?a))
      (in ?p ?t)
    )
  )
)
