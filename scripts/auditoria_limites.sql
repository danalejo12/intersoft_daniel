-- Generado por scripts/generar_auditoria_limites.py a partir de LIMITES. SOLO LECTURA.
-- Cada fila es un registro que no cumple las reglas nuevas: campo, id, largo y regla.
SELECT 'core.Empresa.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_negocio 2-50' AS regla FROM core_empresa WHERE length(nombre) > 50 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Empresa.nit' AS campo, id::text AS id, length(nit) AS largo, 'documento 3-20' AS regla FROM core_empresa WHERE length(nit) > 20 OR (nit <> '' AND length(trim(nit)) < 3)
UNION ALL
SELECT 'core.Empresa.slug' AS campo, id::text AS id, length(slug) AS largo, 'máximo 80' AS regla FROM core_empresa WHERE length(slug) > 80
UNION ALL
SELECT 'core.Empresa.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_empresa WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.Empresa.telefono' AS campo, id::text AS id, length(telefono) AS largo, 'telefono 7-20' AS regla FROM core_empresa WHERE length(telefono) > 20 OR (telefono <> '' AND length(trim(telefono)) < 7)
UNION ALL
SELECT 'core.Empresa.direccion' AS campo, id::text AS id, length(direccion) AS largo, 'direccion 6-50' AS regla FROM core_empresa WHERE length(direccion) > 50 OR (direccion <> '' AND length(trim(direccion)) < 6)
UNION ALL
SELECT 'core.Empresa.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto 3-250' AS regla FROM core_empresa WHERE length(descripcion) > 250 OR (descripcion <> '' AND length(trim(descripcion)) < 3)
UNION ALL
SELECT 'core.Empresa.sitio_web' AS campo, id::text AS id, length(sitio_web) AS largo, 'máximo 200' AS regla FROM core_empresa WHERE length(sitio_web) > 200
UNION ALL
SELECT 'core.Empresa.plan' AS campo, id::text AS id, length(plan) AS largo, 'máximo 20' AS regla FROM core_empresa WHERE length(plan) > 20
UNION ALL
SELECT 'core.Usuario.password' AS campo, id::text AS id, length(password) AS largo, 'máximo 128' AS regla FROM core_usuario WHERE length(password) > 128
UNION ALL
SELECT 'core.Usuario.username' AS campo, id::text AS id, length(username) AS largo, 'máximo 150' AS regla FROM core_usuario WHERE length(username) > 150
UNION ALL
SELECT 'core.Usuario.first_name' AS campo, id::text AS id, length(first_name) AS largo, 'nombre_persona 2-25' AS regla FROM core_usuario WHERE length(first_name) > 25 OR (first_name <> '' AND length(trim(first_name)) < 2)
UNION ALL
SELECT 'core.Usuario.last_name' AS campo, id::text AS id, length(last_name) AS largo, 'nombre_persona 2-25' AS regla FROM core_usuario WHERE length(last_name) > 25 OR (last_name <> '' AND length(trim(last_name)) < 2)
UNION ALL
SELECT 'core.Usuario.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_usuario WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.Usuario.telefono' AS campo, id::text AS id, length(telefono) AS largo, 'telefono 7-20' AS regla FROM core_usuario WHERE length(telefono) > 20 OR (telefono <> '' AND length(trim(telefono)) < 7)
UNION ALL
SELECT 'core.Usuario.cargo' AS campo, id::text AS id, length(cargo) AS largo, 'nombre_general 2-40' AS regla FROM core_usuario WHERE length(cargo) > 40 OR (cargo <> '' AND length(trim(cargo)) < 2)
UNION ALL
SELECT 'core.Usuario.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto 3-250' AS regla FROM core_usuario WHERE length(descripcion) > 250 OR (descripcion <> '' AND length(trim(descripcion)) < 3)
UNION ALL
SELECT 'core.Permiso.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'máximo 60' AS regla FROM core_permiso WHERE length(codigo) > 60
UNION ALL
SELECT 'core.Permiso.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'máximo 200' AS regla FROM core_permiso WHERE length(descripcion) > 200
UNION ALL
SELECT 'core.Rol.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_rol WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Rol.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto 3-250' AS regla FROM core_rol WHERE length(descripcion) > 250 OR (descripcion <> '' AND length(trim(descripcion)) < 3)
UNION ALL
SELECT 'core.Cliente.tipo_documento' AS campo, id::text AS id, length(tipo_documento) AS largo, 'máximo 5' AS regla FROM core_cliente WHERE length(tipo_documento) > 5
UNION ALL
SELECT 'core.Cliente.numero_documento' AS campo, id::text AS id, length(numero_documento) AS largo, 'documento 3-20' AS regla FROM core_cliente WHERE length(numero_documento) > 20 OR (numero_documento <> '' AND length(trim(numero_documento)) < 3)
UNION ALL
SELECT 'core.Cliente.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'máximo 60' AS regla FROM core_cliente WHERE length(nombre) > 60
UNION ALL
SELECT 'core.Cliente.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_cliente WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.Cliente.telefono' AS campo, id::text AS id, length(telefono) AS largo, 'telefono 7-20' AS regla FROM core_cliente WHERE length(telefono) > 20 OR (telefono <> '' AND length(trim(telefono)) < 7)
UNION ALL
SELECT 'core.Cliente.direccion' AS campo, id::text AS id, length(direccion) AS largo, 'direccion 6-50' AS regla FROM core_cliente WHERE length(direccion) > 50 OR (direccion <> '' AND length(trim(direccion)) < 6)
UNION ALL
SELECT 'core.Categoria.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_categoria WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Producto.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'codigo 1-40' AS regla FROM core_producto WHERE length(codigo) > 40 OR (codigo <> '' AND length(trim(codigo)) < 1)
UNION ALL
SELECT 'core.Producto.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_producto 3-80' AS regla FROM core_producto WHERE length(nombre) > 80 OR (nombre <> '' AND length(trim(nombre)) < 3)
UNION ALL
SELECT 'core.Producto.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto_largo 10-500' AS regla FROM core_producto WHERE length(descripcion) > 500 OR (descripcion <> '' AND length(trim(descripcion)) < 10)
UNION ALL
SELECT 'core.Producto.imagen_credito' AS campo, id::text AS id, length(imagen_credito) AS largo, 'texto 3-250' AS regla FROM core_producto WHERE length(imagen_credito) > 250 OR (imagen_credito <> '' AND length(trim(imagen_credito)) < 3)
UNION ALL
SELECT 'core.Producto.imagen_fuente' AS campo, id::text AS id, length(imagen_fuente) AS largo, 'máximo 200' AS regla FROM core_producto WHERE length(imagen_fuente) > 200
UNION ALL
SELECT 'core.MovimientoInventario.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 10' AS regla FROM core_movimientoinventario WHERE length(tipo) > 10
UNION ALL
SELECT 'core.MovimientoInventario.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'referencia 2-60' AS regla FROM core_movimientoinventario WHERE length(referencia) > 60 OR (referencia <> '' AND length(trim(referencia)) < 2)
UNION ALL
SELECT 'core.Bodega.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_bodega WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Bodega.direccion' AS campo, id::text AS id, length(direccion) AS largo, 'direccion 6-50' AS regla FROM core_bodega WHERE length(direccion) > 50 OR (direccion <> '' AND length(trim(direccion)) < 6)
UNION ALL
SELECT 'core.TrasladoBodega.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 15' AS regla FROM core_trasladobodega WHERE length(estado) > 15
UNION ALL
SELECT 'core.ConteoFisico.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto 3-250' AS regla FROM core_conteofisico WHERE length(observaciones) > 250 OR (observaciones <> '' AND length(trim(observaciones)) < 3)
UNION ALL
SELECT 'core.Factura.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 10' AS regla FROM core_factura WHERE length(estado) > 10
UNION ALL
SELECT 'core.Factura.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_factura WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'core.Factura.cliente_nombre' AS campo, id::text AS id, length(cliente_nombre) AS largo, 'máximo 150' AS regla FROM core_factura WHERE length(cliente_nombre) > 150
UNION ALL
SELECT 'core.Factura.cliente_documento' AS campo, id::text AS id, length(cliente_documento) AS largo, 'máximo 30' AS regla FROM core_factura WHERE length(cliente_documento) > 30
UNION ALL
SELECT 'core.Factura.empresa_nombre' AS campo, id::text AS id, length(empresa_nombre) AS largo, 'máximo 150' AS regla FROM core_factura WHERE length(empresa_nombre) > 150
UNION ALL
SELECT 'core.Factura.empresa_nit' AS campo, id::text AS id, length(empresa_nit) AS largo, 'máximo 30' AS regla FROM core_factura WHERE length(empresa_nit) > 30
UNION ALL
SELECT 'core.Factura.empresa_direccion' AS campo, id::text AS id, length(empresa_direccion) AS largo, 'máximo 250' AS regla FROM core_factura WHERE length(empresa_direccion) > 250
UNION ALL
SELECT 'core.Factura.empresa_telefono' AS campo, id::text AS id, length(empresa_telefono) AS largo, 'máximo 30' AS regla FROM core_factura WHERE length(empresa_telefono) > 30
UNION ALL
SELECT 'core.Factura.estado_dian' AS campo, id::text AS id, length(estado_dian) AS largo, 'máximo 15' AS regla FROM core_factura WHERE length(estado_dian) > 15
UNION ALL
SELECT 'core.Factura.cufe' AS campo, id::text AS id, length(cufe) AS largo, 'máximo 120' AS regla FROM core_factura WHERE length(cufe) > 120
UNION ALL
SELECT 'core.Factura.cude_nota_credito' AS campo, id::text AS id, length(cude_nota_credito) AS largo, 'máximo 120' AS regla FROM core_factura WHERE length(cude_nota_credito) > 120
UNION ALL
SELECT 'core.Factura.dian_xml_url' AS campo, id::text AS id, length(dian_xml_url) AS largo, 'máximo 200' AS regla FROM core_factura WHERE length(dian_xml_url) > 200
UNION ALL
SELECT 'core.Factura.dian_pdf_url' AS campo, id::text AS id, length(dian_pdf_url) AS largo, 'máximo 200' AS regla FROM core_factura WHERE length(dian_pdf_url) > 200
UNION ALL
SELECT 'core.Factura.dian_respuesta' AS campo, id::text AS id, length(dian_respuesta) AS largo, 'máximo 250' AS regla FROM core_factura WHERE length(dian_respuesta) > 250
UNION ALL
SELECT 'core.DetalleFactura.nombre_producto' AS campo, id::text AS id, length(nombre_producto) AS largo, 'máximo 150' AS regla FROM core_detallefactura WHERE length(nombre_producto) > 150
UNION ALL
SELECT 'core.Pago.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'máximo 60' AS regla FROM core_pago WHERE length(referencia) > 60
UNION ALL
SELECT 'core.Pago.moneda' AS campo, id::text AS id, length(moneda) AS largo, 'máximo 3' AS regla FROM core_pago WHERE length(moneda) > 3
UNION ALL
SELECT 'core.Pago.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 10' AS regla FROM core_pago WHERE length(estado) > 10
UNION ALL
SELECT 'core.Pago.wompi_transaccion_id' AS campo, id::text AS id, length(wompi_transaccion_id) AS largo, 'máximo 60' AS regla FROM core_pago WHERE length(wompi_transaccion_id) > 60
UNION ALL
SELECT 'core.Pago.metodo_pago' AS campo, id::text AS id, length(metodo_pago) AS largo, 'máximo 30' AS regla FROM core_pago WHERE length(metodo_pago) > 30
UNION ALL
SELECT 'core.ConfiguracionPagos.proveedor' AS campo, id::text AS id, length(proveedor) AS largo, 'máximo 20' AS regla FROM core_configuracionpagos WHERE length(proveedor) > 20
UNION ALL
SELECT 'core.ConfiguracionPagos.modo' AS campo, id::text AS id, length(modo) AS largo, 'máximo 20' AS regla FROM core_configuracionpagos WHERE length(modo) > 20
UNION ALL
SELECT 'core.ConfiguracionPagos.llave_publica' AS campo, id::text AS id, length(llave_publica) AS largo, 'máximo 120' AS regla FROM core_configuracionpagos WHERE length(llave_publica) > 120
UNION ALL
SELECT 'core.ConfiguracionPagos.llave_privada_final' AS campo, id::text AS id, length(llave_privada_final) AS largo, 'máximo 4' AS regla FROM core_configuracionpagos WHERE length(llave_privada_final) > 4
UNION ALL
SELECT 'core.ConfiguracionPagos.secreto_integridad_final' AS campo, id::text AS id, length(secreto_integridad_final) AS largo, 'máximo 4' AS regla FROM core_configuracionpagos WHERE length(secreto_integridad_final) > 4
UNION ALL
SELECT 'core.ConfiguracionPagos.secreto_eventos_final' AS campo, id::text AS id, length(secreto_eventos_final) AS largo, 'máximo 4' AS regla FROM core_configuracionpagos WHERE length(secreto_eventos_final) > 4
UNION ALL
SELECT 'core.ConfiguracionPagos.comercio_verificado' AS campo, id::text AS id, length(comercio_verificado) AS largo, 'máximo 200' AS regla FROM core_configuracionpagos WHERE length(comercio_verificado) > 200
UNION ALL
SELECT 'core.AuditoriaPagos.accion' AS campo, id::text AS id, length(accion) AS largo, 'máximo 30' AS regla FROM core_auditoriapagos WHERE length(accion) > 30
UNION ALL
SELECT 'core.CuponTienda.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'codigo 1-40' AS regla FROM core_cupontienda WHERE length(codigo) > 40 OR (codigo <> '' AND length(trim(codigo)) < 1)
UNION ALL
SELECT 'core.CuponTienda.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 15' AS regla FROM core_cupontienda WHERE length(tipo) > 15
UNION ALL
SELECT 'core.Pedido.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM core_pedido WHERE length(estado) > 20
UNION ALL
SELECT 'core.Pedido.cupon_codigo' AS campo, id::text AS id, length(cupon_codigo) AS largo, 'codigo 1-40' AS regla FROM core_pedido WHERE length(cupon_codigo) > 40 OR (cupon_codigo <> '' AND length(trim(cupon_codigo)) < 1)
UNION ALL
SELECT 'core.Pedido.estado_dispersion' AS campo, id::text AS id, length(estado_dispersion) AS largo, 'máximo 15' AS regla FROM core_pedido WHERE length(estado_dispersion) > 15
UNION ALL
SELECT 'core.Pedido.dispersion_referencia' AS campo, id::text AS id, length(dispersion_referencia) AS largo, 'máximo 80' AS regla FROM core_pedido WHERE length(dispersion_referencia) > 80
UNION ALL
SELECT 'core.Pedido.estado_envio' AS campo, id::text AS id, length(estado_envio) AS largo, 'máximo 20' AS regla FROM core_pedido WHERE length(estado_envio) > 20
UNION ALL
SELECT 'core.Pedido.transportadora' AS campo, id::text AS id, length(transportadora) AS largo, 'nombre_negocio 2-50' AS regla FROM core_pedido WHERE length(transportadora) > 50 OR (transportadora <> '' AND length(trim(transportadora)) < 2)
UNION ALL
SELECT 'core.Pedido.numero_guia' AS campo, id::text AS id, length(numero_guia) AS largo, 'guia 6-40' AS regla FROM core_pedido WHERE length(numero_guia) > 40 OR (numero_guia <> '' AND length(trim(numero_guia)) < 6)
UNION ALL
SELECT 'core.Pedido.url_rastreo' AS campo, id::text AS id, length(url_rastreo) AS largo, 'máximo 300' AS regla FROM core_pedido WHERE length(url_rastreo) > 300
UNION ALL
SELECT 'core.Pedido.reembolso_referencia' AS campo, id::text AS id, length(reembolso_referencia) AS largo, 'máximo 80' AS regla FROM core_pedido WHERE length(reembolso_referencia) > 80
UNION ALL
SELECT 'core.Pedido.reembolso_nota' AS campo, id::text AS id, length(reembolso_nota) AS largo, 'texto 3-250' AS regla FROM core_pedido WHERE length(reembolso_nota) > 250 OR (reembolso_nota <> '' AND length(trim(reembolso_nota)) < 3)
UNION ALL
SELECT 'core.Pedido.tipo_documento' AS campo, id::text AS id, length(tipo_documento) AS largo, 'máximo 5' AS regla FROM core_pedido WHERE length(tipo_documento) > 5
UNION ALL
SELECT 'core.Pedido.numero_documento' AS campo, id::text AS id, length(numero_documento) AS largo, 'documento 3-20' AS regla FROM core_pedido WHERE length(numero_documento) > 20 OR (numero_documento <> '' AND length(trim(numero_documento)) < 3)
UNION ALL
SELECT 'core.Pedido.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_completo 5-60' AS regla FROM core_pedido WHERE length(nombre) > 60 OR (nombre <> '' AND length(trim(nombre)) < 5)
UNION ALL
SELECT 'core.Pedido.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_pedido WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.Pedido.telefono' AS campo, id::text AS id, length(telefono) AS largo, 'telefono 7-20' AS regla FROM core_pedido WHERE length(telefono) > 20 OR (telefono <> '' AND length(trim(telefono)) < 7)
UNION ALL
SELECT 'core.Pedido.departamento' AS campo, id::text AS id, length(departamento) AS largo, 'máximo 60' AS regla FROM core_pedido WHERE length(departamento) > 60
UNION ALL
SELECT 'core.Pedido.departamento' AS campo, id::text AS id, length(departamento) AS largo, 'fuera de la lista: ' || departamento AS regla FROM core_pedido WHERE departamento NOT IN ('Amazonas', 'Antioquia', 'Arauca', 'Atlántico', 'Bogotá D.C.', 'Bolívar', 'Boyacá', 'Caldas', 'Caquetá', 'Casanare', 'Cauca', 'Cesar', 'Chocó', 'Córdoba', 'Cundinamarca', 'Guainía', 'Guaviare', 'Huila', 'La Guajira', 'Magdalena', 'Meta', 'Nariño', 'Norte de Santander', 'Putumayo', 'Quindío', 'Risaralda', 'Archipiélago de San Andrés, Providencia y Santa Catalina', 'Santander', 'Sucre', 'Tolima', 'Valle del Cauca', 'Vaupés', 'Vichada')
UNION ALL
SELECT 'core.Pedido.ciudad' AS campo, id::text AS id, length(ciudad) AS largo, 'ciudad 3-30' AS regla FROM core_pedido WHERE length(ciudad) > 30 OR (ciudad <> '' AND length(trim(ciudad)) < 3)
UNION ALL
SELECT 'core.Pedido.direccion' AS campo, id::text AS id, length(direccion) AS largo, 'direccion 6-50' AS regla FROM core_pedido WHERE length(direccion) > 50 OR (direccion <> '' AND length(trim(direccion)) < 6)
UNION ALL
SELECT 'core.Pedido.indicaciones' AS campo, id::text AS id, length(indicaciones) AS largo, 'texto 3-250' AS regla FROM core_pedido WHERE length(indicaciones) > 250 OR (indicaciones <> '' AND length(trim(indicaciones)) < 3)
UNION ALL
SELECT 'core.Comentario.texto' AS campo, id::text AS id, length(texto) AS largo, 'texto 3-250' AS regla FROM core_comentario WHERE length(texto) > 250 OR (texto <> '' AND length(trim(texto)) < 3)
UNION ALL
SELECT 'core.AvisoStock.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_avisostock WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.TurnoCaja.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_turnocaja WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'core.PagoCaja.metodo' AS campo, id::text AS id, length(metodo) AS largo, 'máximo 15' AS regla FROM core_pagocaja WHERE length(metodo) > 15
UNION ALL
SELECT 'core.PagoCaja.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'referencia 2-60' AS regla FROM core_pagocaja WHERE length(referencia) > 60 OR (referencia <> '' AND length(trim(referencia)) < 2)
UNION ALL
SELECT 'core.EjecucionTarea.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'máximo 60' AS regla FROM core_ejecuciontarea WHERE length(nombre) > 60
UNION ALL
SELECT 'core.EjecucionTarea.ultimo_resultado' AS campo, id::text AS id, length(ultimo_resultado) AS largo, 'máximo 500' AS regla FROM core_ejecuciontarea WHERE length(ultimo_resultado) > 500
UNION ALL
SELECT 'core.EjecucionTarea.ultimo_error' AS campo, id::text AS id, length(ultimo_error) AS largo, 'máximo 500' AS regla FROM core_ejecuciontarea WHERE length(ultimo_error) > 500
UNION ALL
SELECT 'core.Proveedor.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_negocio 2-50' AS regla FROM core_proveedor WHERE length(nombre) > 50 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Proveedor.documento' AS campo, id::text AS id, length(documento) AS largo, 'documento 3-20' AS regla FROM core_proveedor WHERE length(documento) > 20 OR (documento <> '' AND length(trim(documento)) < 3)
UNION ALL
SELECT 'core.Proveedor.email' AS campo, id::text AS id, length(email) AS largo, 'correo 6-80' AS regla FROM core_proveedor WHERE length(email) > 80 OR (email <> '' AND length(trim(email)) < 6)
UNION ALL
SELECT 'core.Proveedor.telefono' AS campo, id::text AS id, length(telefono) AS largo, 'telefono 7-20' AS regla FROM core_proveedor WHERE length(telefono) > 20 OR (telefono <> '' AND length(trim(telefono)) < 7)
UNION ALL
SELECT 'core.Proveedor.direccion' AS campo, id::text AS id, length(direccion) AS largo, 'direccion 6-50' AS regla FROM core_proveedor WHERE length(direccion) > 50 OR (direccion <> '' AND length(trim(direccion)) < 6)
UNION ALL
SELECT 'core.Compra.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'referencia 2-60' AS regla FROM core_compra WHERE length(referencia) > 60 OR (referencia <> '' AND length(trim(referencia)) < 2)
UNION ALL
SELECT 'core.Compra.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_compra WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'core.CuentaTesoreria.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_cuentatesoreria WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.CuentaTesoreria.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 10' AS regla FROM core_cuentatesoreria WHERE length(tipo) > 10
UNION ALL
SELECT 'core.CuentaCartera.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 10' AS regla FROM core_cuentacartera WHERE length(tipo) > 10
UNION ALL
SELECT 'core.CuentaCartera.tercero' AS campo, id::text AS id, length(tercero) AS largo, 'nombre_negocio 2-50' AS regla FROM core_cuentacartera WHERE length(tercero) > 50 OR (tercero <> '' AND length(trim(tercero)) < 2)
UNION ALL
SELECT 'core.CuentaCartera.concepto' AS campo, id::text AS id, length(concepto) AS largo, 'texto 3-250' AS regla FROM core_cuentacartera WHERE length(concepto) > 250 OR (concepto <> '' AND length(trim(concepto)) < 3)
UNION ALL
SELECT 'core.MovimientoTesoreria.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 10' AS regla FROM core_movimientotesoreria WHERE length(tipo) > 10
UNION ALL
SELECT 'core.MovimientoTesoreria.concepto' AS campo, id::text AS id, length(concepto) AS largo, 'texto 3-250' AS regla FROM core_movimientotesoreria WHERE length(concepto) > 250 OR (concepto <> '' AND length(trim(concepto)) < 3)
UNION ALL
SELECT 'core.MovimientoTesoreria.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'referencia 2-60' AS regla FROM core_movimientotesoreria WHERE length(referencia) > 60 OR (referencia <> '' AND length(trim(referencia)) < 2)
UNION ALL
SELECT 'core.CuentaContable.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'codigo 1-40' AS regla FROM core_cuentacontable WHERE length(codigo) > 40 OR (codigo <> '' AND length(trim(codigo)) < 1)
UNION ALL
SELECT 'core.CuentaContable.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_cuentacontable WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.CuentaContable.naturaleza' AS campo, id::text AS id, length(naturaleza) AS largo, 'máximo 10' AS regla FROM core_cuentacontable WHERE length(naturaleza) > 10
UNION ALL
SELECT 'core.AsientoContable.concepto' AS campo, id::text AS id, length(concepto) AS largo, 'texto 3-250' AS regla FROM core_asientocontable WHERE length(concepto) > 250 OR (concepto <> '' AND length(trim(concepto)) < 3)
UNION ALL
SELECT 'core.AsientoContable.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'referencia 2-60' AS regla FROM core_asientocontable WHERE length(referencia) > 60 OR (referencia <> '' AND length(trim(referencia)) < 2)
UNION ALL
SELECT 'core.Empleado.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_completo 5-60' AS regla FROM core_empleado WHERE length(nombre) > 60 OR (nombre <> '' AND length(trim(nombre)) < 5)
UNION ALL
SELECT 'core.Empleado.documento' AS campo, id::text AS id, length(documento) AS largo, 'documento 3-20' AS regla FROM core_empleado WHERE length(documento) > 20 OR (documento <> '' AND length(trim(documento)) < 3)
UNION ALL
SELECT 'core.Empleado.cargo' AS campo, id::text AS id, length(cargo) AS largo, 'nombre_general 2-40' AS regla FROM core_empleado WHERE length(cargo) > 40 OR (cargo <> '' AND length(trim(cargo)) < 2)
UNION ALL
SELECT 'core.LiquidacionNomina.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_liquidacionnomina WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'core.OrdenProduccion.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_ordenproduccion WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'core.Servicio.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM core_servicio WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'core.Cita.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 12' AS regla FROM core_cita WHERE length(estado) > 12
UNION ALL
SELECT 'core.Cita.observaciones' AS campo, id::text AS id, length(observaciones) AS largo, 'texto_largo 10-500' AS regla FROM core_cita WHERE length(observaciones) > 500 OR (observaciones <> '' AND length(trim(observaciones)) < 10)
UNION ALL
SELECT 'suscripciones.Plan.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'máximo 40' AS regla FROM suscripciones_plan WHERE length(codigo) > 40
UNION ALL
SELECT 'suscripciones.Plan.nombre' AS campo, id::text AS id, length(nombre) AS largo, 'nombre_general 2-40' AS regla FROM suscripciones_plan WHERE length(nombre) > 40 OR (nombre <> '' AND length(trim(nombre)) < 2)
UNION ALL
SELECT 'suscripciones.Suscripcion.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 15' AS regla FROM suscripciones_suscripcion WHERE length(estado) > 15
UNION ALL
SELECT 'suscripciones.Suscripcion.ciclo' AS campo, id::text AS id, length(ciclo) AS largo, 'máximo 10' AS regla FROM suscripciones_suscripcion WHERE length(ciclo) > 10
UNION ALL
SELECT 'suscripciones.HistorialSuscripcion.estado_anterior' AS campo, id::text AS id, length(estado_anterior) AS largo, 'máximo 15' AS regla FROM suscripciones_historialsuscripcion WHERE length(estado_anterior) > 15
UNION ALL
SELECT 'suscripciones.HistorialSuscripcion.estado_nuevo' AS campo, id::text AS id, length(estado_nuevo) AS largo, 'máximo 15' AS regla FROM suscripciones_historialsuscripcion WHERE length(estado_nuevo) > 15
UNION ALL
SELECT 'suscripciones.HistorialSuscripcion.motivo' AS campo, id::text AS id, length(motivo) AS largo, 'texto 3-250' AS regla FROM suscripciones_historialsuscripcion WHERE length(motivo) > 250 OR (motivo <> '' AND length(trim(motivo)) < 3)
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.ciclo' AS campo, id::text AS id, length(ciclo) AS largo, 'máximo 10' AS regla FROM suscripciones_cobrosuscripcion WHERE length(ciclo) > 10
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.referencia' AS campo, id::text AS id, length(referencia) AS largo, 'máximo 60' AS regla FROM suscripciones_cobrosuscripcion WHERE length(referencia) > 60
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.moneda' AS campo, id::text AS id, length(moneda) AS largo, 'máximo 3' AS regla FROM suscripciones_cobrosuscripcion WHERE length(moneda) > 3
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM suscripciones_cobrosuscripcion WHERE length(estado) > 20
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.transaccion_id' AS campo, id::text AS id, length(transaccion_id) AS largo, 'máximo 60' AS regla FROM suscripciones_cobrosuscripcion WHERE length(transaccion_id) > 60
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.metodo_pago' AS campo, id::text AS id, length(metodo_pago) AS largo, 'máximo 30' AS regla FROM suscripciones_cobrosuscripcion WHERE length(metodo_pago) > 30
UNION ALL
SELECT 'suscripciones.CobroSuscripcion.detalle' AS campo, id::text AS id, length(detalle) AS largo, 'máximo 255' AS regla FROM suscripciones_cobrosuscripcion WHERE length(detalle) > 255
UNION ALL
SELECT 'suscripciones.CuponPlan.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'codigo 1-40' AS regla FROM suscripciones_cuponplan WHERE length(codigo) > 40 OR (codigo <> '' AND length(trim(codigo)) < 1)
UNION ALL
SELECT 'suscripciones.CuponPlan.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 15' AS regla FROM suscripciones_cuponplan WHERE length(tipo) > 15
UNION ALL
SELECT 'plataforma.RolPlataforma.rol' AS campo, id::text AS id, length(rol) AS largo, 'máximo 20' AS regla FROM plataforma_rolplataforma WHERE length(rol) > 20
UNION ALL
SELECT 'plataforma.AuditoriaPlataforma.accion' AS campo, id::text AS id, length(accion) AS largo, 'máximo 80' AS regla FROM plataforma_auditoriaplataforma WHERE length(accion) > 80
UNION ALL
SELECT 'plataforma.AuditoriaPlataforma.objeto_tipo' AS campo, id::text AS id, length(objeto_tipo) AS largo, 'máximo 60' AS regla FROM plataforma_auditoriaplataforma WHERE length(objeto_tipo) > 60
UNION ALL
SELECT 'plataforma.AuditoriaPlataforma.objeto_id' AS campo, id::text AS id, length(objeto_id) AS largo, 'máximo 60' AS regla FROM plataforma_auditoriaplataforma WHERE length(objeto_id) > 60
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.modo' AS campo, id::text AS id, length(modo) AS largo, 'máximo 20' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(modo) > 20
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.llave_publica' AS campo, id::text AS id, length(llave_publica) AS largo, 'máximo 120' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(llave_publica) > 120
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.llave_privada_final' AS campo, id::text AS id, length(llave_privada_final) AS largo, 'máximo 4' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(llave_privada_final) > 4
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.secreto_integridad_final' AS campo, id::text AS id, length(secreto_integridad_final) AS largo, 'máximo 4' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(secreto_integridad_final) > 4
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.secreto_eventos_final' AS campo, id::text AS id, length(secreto_eventos_final) AS largo, 'máximo 4' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(secreto_eventos_final) > 4
UNION ALL
SELECT 'plataforma.ConfiguracionCobroPlataforma.comercio_verificado' AS campo, id::text AS id, length(comercio_verificado) AS largo, 'máximo 200' AS regla FROM plataforma_configuracioncobroplataforma WHERE length(comercio_verificado) > 200
UNION ALL
SELECT 'plataforma.AnuncioGlobal.titulo' AS campo, id::text AS id, length(titulo) AS largo, 'texto 3-250' AS regla FROM plataforma_anuncioglobal WHERE length(titulo) > 250 OR (titulo <> '' AND length(trim(titulo)) < 3)
UNION ALL
SELECT 'plataforma.AnuncioGlobal.mensaje' AS campo, id::text AS id, length(mensaje) AS largo, 'texto_largo 10-500' AS regla FROM plataforma_anuncioglobal WHERE length(mensaje) > 500 OR (mensaje <> '' AND length(trim(mensaje)) < 10)
UNION ALL
SELECT 'plataforma.AnuncioGlobal.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 20' AS regla FROM plataforma_anuncioglobal WHERE length(tipo) > 20
UNION ALL
SELECT 'plataforma.FeatureFlag.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'máximo 60' AS regla FROM plataforma_featureflag WHERE length(codigo) > 60
UNION ALL
SELECT 'pqrs.PQRS.radicado' AS campo, id::text AS id, length(radicado) AS largo, 'máximo 24' AS regla FROM pqrs_pqrs WHERE length(radicado) > 24
UNION ALL
SELECT 'pqrs.PQRS.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 20' AS regla FROM pqrs_pqrs WHERE length(tipo) > 20
UNION ALL
SELECT 'pqrs.PQRS.flujo' AS campo, id::text AS id, length(flujo) AS largo, 'máximo 1' AS regla FROM pqrs_pqrs WHERE length(flujo) > 1
UNION ALL
SELECT 'pqrs.PQRS.asunto' AS campo, id::text AS id, length(asunto) AS largo, 'texto 3-250' AS regla FROM pqrs_pqrs WHERE length(asunto) > 250 OR (asunto <> '' AND length(trim(asunto)) < 3)
UNION ALL
SELECT 'pqrs.PQRS.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto_legal 20-2000' AS regla FROM pqrs_pqrs WHERE length(descripcion) > 2000 OR (descripcion <> '' AND length(trim(descripcion)) < 20)
UNION ALL
SELECT 'pqrs.PQRS.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM pqrs_pqrs WHERE length(estado) > 20
UNION ALL
SELECT 'pqrs.PQRS.prioridad' AS campo, id::text AS id, length(prioridad) AS largo, 'máximo 15' AS regla FROM pqrs_pqrs WHERE length(prioridad) > 15
UNION ALL
SELECT 'pqrs.PQRS.comentario_satisfaccion' AS campo, id::text AS id, length(comentario_satisfaccion) AS largo, 'texto 3-250' AS regla FROM pqrs_pqrs WHERE length(comentario_satisfaccion) > 250 OR (comentario_satisfaccion <> '' AND length(trim(comentario_satisfaccion)) < 3)
UNION ALL
SELECT 'pqrs.MensajePQRS.texto' AS campo, id::text AS id, length(texto) AS largo, 'texto_legal 20-2000' AS regla FROM pqrs_mensajepqrs WHERE length(texto) > 2000 OR (texto <> '' AND length(trim(texto)) < 20)
UNION ALL
SELECT 'soporte.ErrorRegistrado.huella' AS campo, id::text AS id, length(huella) AS largo, 'máximo 64' AS regla FROM soporte_errorregistrado WHERE length(huella) > 64
UNION ALL
SELECT 'soporte.ErrorRegistrado.tipo_excepcion' AS campo, id::text AS id, length(tipo_excepcion) AS largo, 'máximo 120' AS regla FROM soporte_errorregistrado WHERE length(tipo_excepcion) > 120
UNION ALL
SELECT 'soporte.ErrorRegistrado.archivo' AS campo, id::text AS id, length(archivo) AS largo, 'máximo 255' AS regla FROM soporte_errorregistrado WHERE length(archivo) > 255
UNION ALL
SELECT 'soporte.ErrorRegistrado.url' AS campo, id::text AS id, length(url) AS largo, 'máximo 500' AS regla FROM soporte_errorregistrado WHERE length(url) > 500
UNION ALL
SELECT 'soporte.ErrorRegistrado.metodo' AS campo, id::text AS id, length(metodo) AS largo, 'máximo 12' AS regla FROM soporte_errorregistrado WHERE length(metodo) > 12
UNION ALL
SELECT 'soporte.ErrorRegistrado.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM soporte_errorregistrado WHERE length(estado) > 20
UNION ALL
SELECT 'soporte.ReporteProblema.url' AS campo, id::text AS id, length(url) AS largo, 'máximo 500' AS regla FROM soporte_reporteproblema WHERE length(url) > 500
UNION ALL
SELECT 'soporte.ReporteProblema.navegador' AS campo, id::text AS id, length(navegador) AS largo, 'máximo 300' AS regla FROM soporte_reporteproblema WHERE length(navegador) > 300
UNION ALL
SELECT 'soporte.ReporteProblema.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto_largo 10-500' AS regla FROM soporte_reporteproblema WHERE length(descripcion) > 500 OR (descripcion <> '' AND length(trim(descripcion)) < 10)
UNION ALL
SELECT 'soporte.ReporteProblema.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM soporte_reporteproblema WHERE length(estado) > 20
UNION ALL
SELECT 'soporte.ComentarioWidget.comentario' AS campo, id::text AS id, length(comentario) AS largo, 'texto 3-250' AS regla FROM soporte_comentariowidget WHERE length(comentario) > 250 OR (comentario <> '' AND length(trim(comentario)) < 3)
UNION ALL
SELECT 'soporte.ComentarioWidget.pantalla' AS campo, id::text AS id, length(pantalla) AS largo, 'máximo 500' AS regla FROM soporte_comentariowidget WHERE length(pantalla) > 500
UNION ALL
SELECT 'soporte.EncuestaNPS.comentario' AS campo, id::text AS id, length(comentario) AS largo, 'texto 3-250' AS regla FROM soporte_encuestanps WHERE length(comentario) > 250 OR (comentario <> '' AND length(trim(comentario)) < 3)
UNION ALL
SELECT 'soporte.EncuestaNPS.pantalla' AS campo, id::text AS id, length(pantalla) AS largo, 'máximo 500' AS regla FROM soporte_encuestanps WHERE length(pantalla) > 500
UNION ALL
SELECT 'soporte.Idea.titulo' AS campo, id::text AS id, length(titulo) AS largo, 'texto 3-250' AS regla FROM soporte_idea WHERE length(titulo) > 250 OR (titulo <> '' AND length(trim(titulo)) < 3)
UNION ALL
SELECT 'soporte.Idea.descripcion' AS campo, id::text AS id, length(descripcion) AS largo, 'texto_largo 10-500' AS regla FROM soporte_idea WHERE length(descripcion) > 500 OR (descripcion <> '' AND length(trim(descripcion)) < 10)
UNION ALL
SELECT 'soporte.Idea.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM soporte_idea WHERE length(estado) > 20
UNION ALL
SELECT 'datos_personales.AutorizacionDatos.version_politica' AS campo, id::text AS id, length(version_politica) AS largo, 'máximo 40' AS regla FROM datos_personales_autorizaciondatos WHERE length(version_politica) > 40
UNION ALL
SELECT 'datos_personales.AutorizacionDatos.medio' AS campo, id::text AS id, length(medio) AS largo, 'máximo 40' AS regla FROM datos_personales_autorizaciondatos WHERE length(medio) > 40
UNION ALL
SELECT 'datos_personales.AutorizacionDatos.navegador' AS campo, id::text AS id, length(navegador) AS largo, 'máximo 300' AS regla FROM datos_personales_autorizaciondatos WHERE length(navegador) > 300
UNION ALL
SELECT 'datos_personales.SolicitudDatos.radicado' AS campo, id::text AS id, length(radicado) AS largo, 'máximo 20' AS regla FROM datos_personales_solicituddatos WHERE length(radicado) > 20
UNION ALL
SELECT 'datos_personales.SolicitudDatos.tipo' AS campo, id::text AS id, length(tipo) AS largo, 'máximo 20' AS regla FROM datos_personales_solicituddatos WHERE length(tipo) > 20
UNION ALL
SELECT 'datos_personales.SolicitudDatos.detalle' AS campo, id::text AS id, length(detalle) AS largo, 'texto_legal 20-2000' AS regla FROM datos_personales_solicituddatos WHERE length(detalle) > 2000 OR (detalle <> '' AND length(trim(detalle)) < 20)
UNION ALL
SELECT 'datos_personales.SolicitudDatos.estado' AS campo, id::text AS id, length(estado) AS largo, 'máximo 20' AS regla FROM datos_personales_solicituddatos WHERE length(estado) > 20
UNION ALL
SELECT 'datos_personales.SolicitudDatos.respuesta' AS campo, id::text AS id, length(respuesta) AS largo, 'texto_legal 20-2000' AS regla FROM datos_personales_solicituddatos WHERE length(respuesta) > 2000 OR (respuesta <> '' AND length(trim(respuesta)) < 20)
UNION ALL
SELECT 'core.Producto.codigo' AS campo, id::text AS id, length(codigo) AS largo, 'con espacios o minúsculas: ' || codigo AS regla FROM core_producto WHERE codigo ~ '\s' OR codigo <> upper(codigo)
UNION ALL
SELECT 'core.Empresa.nit' AS campo, id::text AS id, length(nit) AS largo, 'sin dígito de verificación: ' || nit AS regla FROM core_empresa WHERE nit !~ '^[0-9]{6,10}-[0-9]$'
ORDER BY campo, largo DESC;
