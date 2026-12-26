"""Every format that the program can write, with its writer."""

from collections.abc import Mapping

from transaction_classification.adapters.csv_writer import CsvWriter
from transaction_classification.adapters.qif_writer import QifWriter
from transaction_classification.application.export_file import FileWriter
from transaction_classification.application.targets import FileFormat

WRITERS: Mapping[FileFormat, FileWriter] = {
    FileFormat.QIF: QifWriter(),
    FileFormat.CSV: CsvWriter(),
}
