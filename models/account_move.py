from odoo import models, _
from odoo.exceptions import UserError
import base64
from lxml import etree

class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_add_basic_addenda(self):
        for invoice in self:
            domain = [
                ('res_id', '=', invoice.id),
                ('res_model', '=', invoice._name),
                ('name', 'like', invoice.name.replace('/', '_') + '.xml')
            ]
            xml_file = self.env['ir.attachment'].search(domain, limit=1)
            if not xml_file or not xml_file.datas:
                raise UserError(_('La factura aún no tiene un XML timbrado.'))

            # Leer y decodificar XML adjunto
            attch_file = base64.b64decode(xml_file.datas)
            xml_tree = etree.fromstring(attch_file)

            # Namespace
            NSMAP = {'cfdi': 'http://www.sat.gob.mx/cfd/4'}

            # Si ya existe Addenda, lanza error
            if xml_tree.find('{http://www.sat.gob.mx/cfd/4}Addenda') is not None:
                raise UserError(_('Ya existe una Addenda en este XML.'))

            # Genera la adenda básica
            addenda = etree.Element('{http://www.sat.gob.mx/cfd/4}Addenda', nsmap=NSMAP)
            cliente_adicional = etree.SubElement(addenda, 'ClienteAdicional')
            orden_compra = etree.SubElement(cliente_adicional, 'OrdenCompra')
            orden_compra.text = invoice.ref or ''

            # Insertar la adenda antes de </cfdi:Comprobante>
            adenda_xml = etree.tostring(addenda, encoding='utf-8').decode()
            cfdi_data = base64.decodebytes(xml_file.with_context(bin_size=False).datas).decode()
            new_xml = cfdi_data.replace('</cfdi:Comprobante>', adenda_xml + '</cfdi:Comprobante>')

            # Nombre del attachment
            addenda_name = invoice.name.replace('/', '_') + '_addenda.xml'
            existing_addenda = self.env['ir.attachment'].search([
                ('res_id', '=', invoice.id),
                ('res_model', '=', invoice._name),
                ('name', '=', addenda_name)
            ], limit=1)

            if not existing_addenda:
                addenda_attachment = self.env['ir.attachment'].create({
                    'name': addenda_name,
                    'type': 'binary',
                    'datas': base64.encodebytes(new_xml.encode('utf-8')),
                    'res_model': invoice._name,
                    'res_id': invoice.id,
                    'mimetype': 'application/xml',
                })
            else:
                addenda_attachment = existing_addenda
                addenda_attachment.datas = base64.encodebytes(new_xml.encode('utf-8'))

            # ACCIÓN PARA FORZAR DESCARGA
            download_url = '/web/content/%s?download=true' % addenda_attachment.id
            return {
                'type': 'ir.actions.act_url',
                'url': download_url,
                'target': 'self',
            }
