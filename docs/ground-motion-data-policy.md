# Ground-motion data access and redistribution

The checked-in analysis outputs use the corrected El Centro north-south
accelerogram described in [`ground_motions/SOURCE.txt`](../ground_motions/SOURCE.txt).
The raw file is not included because its source page does not state
redistribution terms. The analysis runner checks the documented SHA-256 before
using a locally downloaded copy.

CESMD's [data attribution and use policy](https://www.strongmotioncenter.org/NCESMD/reports/CESMD_DataPolicy.htm)
says its portals serve data deemed publicly available by their owners. CESMD
requests attribution and warns that providers may revise data. This policy
does not grant blanket redistribution permission.

NIED's official [K-NET and KiK-net data-use page](https://www.kyoshin.bosai.go.jp/en/)
requires user registration to download waveforms, requests citation of DOI
[10.17598/NIED.0004](https://doi.org/10.17598/NIED.0004), and prohibits
redistribution, sale, and alteration of its data.

The project therefore does not bundle additional K-NET/KiK-net accelerograms
or claim multi-record validation. Such a study requires records whose owners
permit the intended use and access to their component data. The current
numerical results remain a single-record demonstration.
